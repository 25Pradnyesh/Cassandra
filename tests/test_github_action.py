import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from cassandra_audit.schema import BugClass, Coverage, Finding, Report
from scripts import github_action


@pytest.mark.parametrize("value", ["", "-C.sol", "../outside/C.sol", "../outside", "missing.sol", "notes.txt"])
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
    assert github_action.contract_path(workspace, "internal") == workspace / "contracts"
    with pytest.raises(ValueError):
        github_action.contract_path(workspace, "external")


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
    return SimpleNamespace(workspace=workspace, path=path, output=output, summary=summary, key=key)


def stub_audit(monkeypatch, action, report):
    def run(args, *, cwd, **kwargs):
        assert cwd == Path(github_action.__file__).resolve().parents[1]
        assert args[1:] == ["audit", str(action.path), "--json"]
        assert all(action.key not in arg for arg in args)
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


def test_single_test_file_uses_the_folder_audit_command(action, monkeypatch):
    path = action.path.with_suffix(".t.sol")
    action.path.rename(path)
    path.write_text("interface C { function f() external; }", encoding="utf-8")
    action.path = path
    monkeypatch.setenv("CASSANDRA_CONTRACT", str(path))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("CASSANDRA_CHANGED_ONLY", "true")
    monkeypatch.setenv("CASSANDRA_MAX_FILES", "0")
    stub_audit(monkeypatch, action, Report(target=str(path)))

    assert github_action.main() == 0
    assert action.summary.read_text(encoding="utf-8").startswith("## Cassandra findings\n")


@pytest.fixture
def folder(action, monkeypatch):
    directory = action.path.parent
    for name in (action.path.name, "A.sol", "B.sol", "Unchanged.sol", "Tests.t.sol"):
        (directory / name).write_text("contract C { function f() public {} }", encoding="utf-8")
    event = action.workspace.parent / "event.json"
    event.write_text(json.dumps({"pull_request": {"base": {"sha": "a" * 40}}}), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("CASSANDRA_CONTRACT", directory.name)
    monkeypatch.delenv("CASSANDRA_CHANGED_ONLY", raising=False)
    monkeypatch.delenv("CASSANDRA_MAX_FILES", raising=False)
    action.event = event
    return action


def stub_folder(monkeypatch, folder, changed, reports, *, missing_base=False, cross=None):
    audited = []

    def run(args, *, cwd, **kwargs):
        if args[0] == "git":
            assert cwd == folder.workspace
            if args[1] == "cat-file":
                assert args[2:] == ["-e", "a" * 40 + "^{commit}"]
                return SimpleNamespace(returncode=int(missing_base))
            assert not missing_base
            assert args[1:] == ["diff", "--name-only", "-z", "--diff-filter=ACMR", "a" * 40 + "...HEAD", "--"]
            return SimpleNamespace(stdout=changed, returncode=0)
        assert cwd == Path(github_action.__file__).resolve().parents[1]
        if args[1:5] == ["-I", "-X", "utf8", "-c"]:
            assert "from cassandra_audit.agents.cross import review" in args[5]
            assert args[6:] == [str(folder.path.parent), *(str(folder.path.parent / name) for name in audited)]
            report = cross or Report(target=str(folder.path.parent))
            return SimpleNamespace(stdout=report.model_dump_json(), stderr=f"::error::{folder.key}\n",
                                   returncode=0)
        path = Path(args[2])
        assert args[1:] == ["audit", str(path), "--json"]
        audited.append(path.name)
        report = reports[path.name]
        return SimpleNamespace(stdout=report.model_dump_json() if report else "", stderr="",
                               returncode=int(report is None or bool(report.error)))

    monkeypatch.setattr(github_action.subprocess, "run", run)
    return audited


def read_run(folder):
    output = folder.output.read_text(encoding="utf-8").strip()
    sarif = json.loads(Path(output.removeprefix("sarif=")).read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"
    run, = sarif["runs"]
    return run


@pytest.mark.parametrize("leaked_key", [False, True])
def test_changed_folder_keeps_results_after_failed_audit(folder, monkeypatch, leaked_key):
    finding = Finding(contract="C", function="f", bug_class="other", severity="high", title="finding",
                      explanation="", source="test", confidence=0.9)
    failed = Report(target="B", error=folder.key) if leaked_key else None
    audited = stub_folder(monkeypatch, folder,
                          b"my contracts/C #1.sol\0my contracts/A.sol\0my contracts/B.sol\0"
                          b"my contracts/Tests.t.sol\0../outside.sol\0my contracts/a\nb.sol\0",
                          {"A.sol": Report(target="A", findings=[finding]), "B.sol": failed,
                           "C #1.sol": Report(target="C", findings=[finding.model_copy(update={"bug_class": BugClass.ACCOUNTING})],
                                              coverage=[Coverage(surface="imports", checked=False)])})
    monkeypatch.setenv("CASSANDRA_MAX_FILES", "3")

    assert github_action.main() == 1
    assert audited == ["A.sol", "B.sol", "C #1.sol"]
    run = read_run(folder)
    assert folder.key not in json.dumps(run)
    assert not run["invocations"][0]["executionSuccessful"]
    rules = [rule["id"] for rule in run["tool"]["driver"]["rules"]]
    assert rules == [result["ruleId"] for result in run["results"]] == ["other", "accounting"]
    assert [result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for result in run["results"]] == [
        "my%20contracts/A.sol", "my%20contracts/C%20%231.sol",
    ]
    summary = folder.summary.read_text(encoding="utf-8")
    for line in ("A&#46;sol", "B&#46;sol", "C &#35;1&#46;sol", "High 1", "imports", "1 unchanged contract files"):
        assert line in summary


def test_folder_without_changed_contracts(folder, monkeypatch):
    audited = stub_folder(monkeypatch, folder, b"my contracts/Tests.t.sol\0README.md\0", {})
    monkeypatch.setenv("CASSANDRA_MAX_FILES", "0")
    assert github_action.main() == 0
    assert audited == []
    assert "No contract files changed" in folder.summary.read_text(encoding="utf-8")
    assert read_run(folder)["results"] == []


def test_full_folder_without_auditable_contracts_fails(action, monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("CASSANDRA_CONTRACT", action.path.parent.name)
    audited = stub_folder(monkeypatch, action, b"", {})
    assert github_action.main() == 1
    assert audited == [] and not action.output.exists()
    assert "No auditable contract files found." in action.summary.read_text(encoding="utf-8")


@pytest.mark.parametrize("event, changed_only", [("push", "true"), ("pull_request", "false")])
def test_full_folder_limit(folder, monkeypatch, capsys, event, changed_only):
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("CASSANDRA_CHANGED_ONLY", changed_only)
    monkeypatch.setenv("CASSANDRA_MAX_FILES", "3")
    monkeypatch.setattr(github_action.subprocess, "run", lambda *a, **k: pytest.fail("started a subprocess"))
    assert github_action.main() == 1
    assert "4 contract files to audit. Raise max-files or name a smaller folder." in capsys.readouterr().out


def test_folder_audits_all_on_push(folder, monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    names = ["A.sol", "B.sol", "C #1.sol", "Unchanged.sol"]
    audited = stub_folder(monkeypatch, folder, b"", {name: Report(target=name) for name in names})
    assert github_action.main() == 0
    assert audited == names


def test_changed_folder_reviews_contracts_together(folder, monkeypatch, capsys):
    finding = Finding(contract=folder.path.name, function="f", lines=[1], bug_class="other",
                      severity="high", title="finding", explanation="", source="cross", confidence=0.9)
    audited = stub_folder(monkeypatch, folder, b"my contracts/A.sol\0my contracts/C #1.sol\0",
                          {name: Report(target=name) for name in ("A.sol", folder.path.name)},
                          cross=Report(target=str(folder.path.parent), findings=[finding]))
    monkeypatch.setenv("CASSANDRA_MAX_FILES", "2")
    monkeypatch.setenv("CASSANDRA_FAIL_ON", "high")

    assert github_action.main() == 1
    assert audited == ["A.sol", folder.path.name]
    result, = read_run(folder)["results"]
    location = result["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "my%20contracts/C%20%231.sol"
    assert location["region"]["startLine"] == 1
    assert "# Contracts together\n\n## Cassandra findings\n\nHigh 1" in folder.summary.read_text(encoding="utf-8")
    log = capsys.readouterr().out
    assert folder.key not in log and "| ::error::[redacted]" in log


def test_real_audit_workflow_runs_checkout_action_with_local_model(action, monkeypatch):
    root = Path(github_action.__file__).resolve().parents[1]
    workflow = yaml.load((root / ".github/workflows/real-audit.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert list(workflow["on"]) == ["workflow_dispatch"]
    assert workflow["permissions"] == {"contents": "read"}
    job = workflow["jobs"]["audit"]
    assert job["strategy"]["matrix"]["include"] == [
        {"os": "ubuntu-latest", "model": "qwen2.5-coder:7b"},
        {"os": "macos-latest", "model": "qwen2.5-coder:3b"},
    ]
    audit, = (step for step in job["steps"] if step.get("uses") == "./")
    assert audit["env"]["CASSANDRA_TIMEOUT"] == "7200"
    assert audit["with"]["contract"] == "examples/Treasury.sol"
    assert (root / audit["with"]["contract"]).is_file()
    assert audit["with"]["api-url"] == "http://127.0.0.1:11434/v1" and audit["with"]["api-key"] == "local"
    assert job["steps"][-1]["with"]["path"] == "${{ steps.audit.outputs.sarif }}"
    monkeypatch.setenv("CASSANDRA_API_URL", audit["with"]["api-url"])
    monkeypatch.setenv("CASSANDRA_API_KEY", audit["with"]["api-key"])
    stub_audit(monkeypatch, action, Report(target=str(action.path), coverage=[
        Coverage(surface="local variable", checked=False),
    ]))
    assert github_action.main() == 0
    assert "local variable" in json.dumps(read_run(action))


def test_folder_missing_base(folder, monkeypatch, capsys):
    audited = stub_folder(monkeypatch, folder, b"", {}, missing_base=True)
    assert github_action.main() == 1
    assert audited == []
    assert "fetch-depth: 0 on actions/checkout" in capsys.readouterr().out


@pytest.mark.parametrize("event", ["{", "[]", '{"pull_request":{"base":{"sha":"--help"}}}'])
def test_folder_invalid_event(folder, monkeypatch, capsys, event):
    folder.event.write_text(event, encoding="utf-8")
    monkeypatch.setattr(github_action.subprocess, "run", lambda *a, **k: pytest.fail("started a subprocess"))
    assert github_action.main() == 1
    assert "valid base SHA" in capsys.readouterr().out
