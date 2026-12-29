import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from cassandra_audit.sarif import to_sarif
from cassandra_audit.schema import Coverage, Finding, Report
from scripts import github_action


@pytest.mark.parametrize("value", ["", "-C.sol", "../outside/C.sol", "missing.sol", ".", "notes.txt"])
def test_invalid_contract_paths(tmp_path, value):
    workspace = tmp_path / "checkout"
    workspace.mkdir()
    (workspace / "-C.sol").touch()
    (workspace / "notes.txt").touch()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "C.sol").touch()
    with pytest.raises(ValueError):
        github_action.contract_path(workspace, value)


def test_contract_links(tmp_path):
    workspace = tmp_path / "checkout"
    workspace.mkdir()
    for name, target in (("internal", workspace / "contracts"), ("external", tmp_path / "outside")):
        target.mkdir()
        (target / "C.sol").touch()
        link = workspace / name
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
        else:
            link.symlink_to(target, target_is_directory=True)

    assert github_action.contract_path(workspace, "internal/C.sol") == workspace / "contracts" / "C.sol"
    with pytest.raises(ValueError):
        github_action.contract_path(workspace, "external/C.sol")


@pytest.fixture
def action(tmp_path, monkeypatch):
    workspace = tmp_path / "checkout"
    directory = workspace / "my contracts"
    directory.mkdir(parents=True)
    path = directory / "C #1.sol"
    path.touch()
    for name in ("pyproject.toml", "uv.toml", ".python-version", ".env"):
        (workspace / name).write_text("caller config", encoding="utf-8")
    output = tmp_path / "output"
    summary = tmp_path / "summary"
    key = "example-private-token"
    for name, value in {
        "GITHUB_WORKSPACE": workspace,
        "GITHUB_OUTPUT": output,
        "GITHUB_STEP_SUMMARY": summary,
        "RUNNER_TEMP": tmp_path,
        "CASSANDRA_CONTRACT": path.relative_to(workspace),
        "CASSANDRA_API_URL": "https://example.test/v1",
        "CASSANDRA_API_KEY": key,
        "CASSANDRA_MODEL": "example-model",
        "CASSANDRA_FAIL_ON": "none",
    }.items():
        monkeypatch.setenv(name, str(value))
    return SimpleNamespace(path=path, output=output, summary=summary, key=key)


def stub_audit(monkeypatch, action, report):
    def run(args, *, cwd, **kwargs):
        assert cwd == Path(github_action.__file__).resolve().parents[1]
        assert args[1:5] == ["audit", str(action.path), "--json", "--sarif"]
        assert all(action.key not in arg for arg in args)
        Path(args[-1]).write_text(json.dumps(to_sarif(report, action.path.name)), encoding="utf-8")
        return SimpleNamespace(stdout=report.model_dump_json(), stderr=f"::error::{action.key}\n",
                               returncode=int(bool(report.error)))

    monkeypatch.setattr(github_action.subprocess, "run", run)


@pytest.mark.parametrize(("fail_on", "severity", "error", "status"), [
    ("none", "high", "", 0),
    ("high", "high", "", 1),
    ("high", "medium", "", 0),
    ("none", "low", "provider failed", 1),
])
def test_audit_summary_and_output(action, monkeypatch, fail_on, severity, error, status):
    finding = Finding(contract="C", function="f", bug_class="other", severity=severity, title="finding",
                      explanation="", source="test", confidence=0.9)
    unchecked = Coverage(surface="imports", checked=False, functions=["C.f"], reason="[click](https://example.test)\n## <b>")
    report = Report(target=str(action.path), findings=[
        finding,
        finding.model_copy(update={"severity": "high", "status": "note"}),
        finding.model_copy(update={"severity": "high", "status": "rejected"}),
    ], coverage=[unchecked, Coverage(surface="checked surface", checked=True)], error=error)
    stub_audit(monkeypatch, action, report)
    monkeypatch.setenv("CASSANDRA_FAIL_ON", fail_on)

    assert github_action.main() == status

    summary = action.summary.read_text(encoding="utf-8")
    assert f"High {int(severity == 'high')}, Medium {int(severity == 'medium')}, Low {int(severity == 'low')}" in summary
    assert "## What was not checked" in summary
    assert "imports" in summary and "checked surface" not in summary
    assert "&#91;click&#93;" in summary and "&#60;b&#62;" in summary and "C&#46;f" in summary
    assert "\n## <b>" not in summary and "[click]" not in summary
    assert ("did not complete" in summary) == bool(error)

    output = action.output.read_text(encoding="utf-8").strip()
    assert output.startswith("sarif=")
    sarif = json.loads(Path(output.removeprefix("sarif=")).read_text(encoding="utf-8"))
    results = sarif["runs"][0]["results"]
    assert len(results) == 2
    for finding in results:
        assert finding["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "my%20contracts/C%20%231.sol"


def test_provider_key_is_not_published(action, monkeypatch, capsys):
    report = Report(target=str(action.path), error=action.key, coverage=[
        Coverage(surface="provider", checked=False, reason=action.key),
    ])
    stub_audit(monkeypatch, action, report)
    assert github_action.main() == 1
    assert not action.output.exists()
    assert action.key not in action.summary.read_text(encoding="utf-8")
    log = capsys.readouterr().out
    assert action.key not in log
    assert "| ::error::[redacted]" in log
