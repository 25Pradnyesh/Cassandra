"""Tests for SARIF 2.1.0 conversion and the --sarif CLI option."""

import json
import runpy
import sys
from pathlib import Path

import pytest

from cassandra_audit.sarif import to_sarif
from cassandra_audit.schema import BugClass, Coverage, Finding, Report


def _finding(**overrides) -> Finding:
    base = dict(
        contract="Vault",
        function="withdraw",
        lines=[10, 11],
        bug_class=BugClass.REENTRANCY,
        severity="high",
        title="Reentrancy in withdraw",
        explanation="State is updated after the external call.",
        source="reentrancy",
        confidence=0.9,
    )
    base.update(overrides)
    return Finding(**base)


def test_schema_rules_levels_and_messages():
    report = Report(
        target="Vault.sol",
        findings=[
            _finding(severity="high", status="unconfirmed"),
            _finding(function="sweep", bug_class=BugClass.ACCESS_CONTROL, severity="medium", status="unreviewed"),
            _finding(function="fee", bug_class=BugClass.ACCOUNTING, severity="low", status="unconfirmed"),
            _finding(function="log", bug_class=BugClass.OTHER, severity="high", status="note"),
            _finding(function="dead", bug_class=BugClass.FRONT_RUNNING, severity="high", status="rejected"),
        ],
    )
    sarif = to_sarif(report, "contracts/Vault.sol")

    assert sarif["$schema"] == "https://json.schemastore.org/sarif-2.1.0.json"
    assert sarif["version"] == "2.1.0"
    assert len(sarif["runs"]) == 1

    run = sarif["runs"][0]
    driver = run["tool"]["driver"]
    assert driver["name"] == "Cassandra"
    rule_ids = [r["id"] for r in driver["rules"]]
    assert rule_ids == ["reentrancy", "access_control", "accounting", "other"]
    assert all(r["shortDescription"]["text"] for r in driver["rules"])

    results = run["results"]
    assert [r["level"] for r in results] == ["error", "warning", "note", "note"]
    assert results[0]["message"]["text"] == "Reentrancy in withdraw\n\nState is updated after the external call."
    assert "unreviewed" in results[1]["message"]["text"].lower()
    assert results[0]["locations"][0]["logicalLocations"][0]["fullyQualifiedName"] == "Vault.withdraw"

    serialized = json.dumps(sarif).lower()
    assert "safe" not in serialized
    assert "secure" not in serialized


@pytest.mark.parametrize(
    ("lines", "expected_region"),
    [
        ([], None),
        ([0], None),
        ([7, 8, 20], {"startLine": 7, "endLine": 8}),
    ],
)
def test_odd_lines_regions(lines, expected_region):
    report = Report(target="Vault.sol", findings=[_finding(lines=lines)])
    sarif = to_sarif(report, "Vault.sol")
    physical = sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
    assert physical.get("region") == expected_region


def test_state_and_inheritance_finding_has_type_location():
    report = Report(target="Vault.sol", findings=[_finding(function="state and inheritance", lines=[3])])
    sarif = to_sarif(report, "Vault.sol")
    location, = sarif["runs"][0]["results"][0]["locations"]
    assert location["logicalLocations"] == [{
        "name": "state and inheritance", "fullyQualifiedName": "Vault.state and inheritance", "kind": "type",
    }]


def test_partial_fingerprints_stable_across_line_shifts_and_ordered():
    f1 = _finding(lines=[10, 11])
    f2 = _finding(lines=[30, 31])
    shifted_f1 = _finding(lines=[110, 111])
    shifted_f2 = _finding(lines=[130, 131])

    sarif_a = to_sarif(Report(target="Vault.sol", findings=[f1, f2]), "Vault.sol")
    sarif_b = to_sarif(Report(target="Vault.sol", findings=[shifted_f1, shifted_f2]), "Vault.sol")

    fp_a = [r["partialFingerprints"] for r in sarif_a["runs"][0]["results"]]
    fp_b = [r["partialFingerprints"] for r in sarif_b["runs"][0]["results"]]
    assert fp_a == fp_b
    assert fp_a[0] != fp_a[1]


def test_uri_encoding_spaces_and_non_ascii():
    report = Report(target="café.sol", findings=[_finding()])
    sarif_space = to_sarif(report, ".my dir/my contract.sol")
    sarif_non_ascii = to_sarif(report, "café.sol")

    uri_space = sarif_space["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    uri_non_ascii = sarif_non_ascii["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri_space == ".my%20dir/my%20contract.sol"
    assert uri_non_ascii == "caf%C3%A9.sol"


def test_failed_audit_and_unchecked_coverage():
    report = Report(
        target="Vault.sol",
        coverage=[
            Coverage(surface="reentrancy", checked=True, functions=["Vault.withdraw"]),
            Coverage(
                surface="access_control",
                checked=False,
                functions=["Vault.setOwner"],
                reason="agent timed out",
            ),
        ],
        error="worker crashed",
    )
    sarif = to_sarif(report, "Vault.sol")
    invocation = sarif["runs"][0]["invocations"][0]
    assert invocation["executionSuccessful"] is False

    notifications = invocation["toolExecutionNotifications"]
    assert len(notifications) == 2
    assert notifications[0]["level"] == "warning"
    assert "access_control" in notifications[0]["message"]["text"]
    assert "Vault.setOwner" in notifications[0]["message"]["text"]
    assert "agent timed out" in notifications[0]["message"]["text"]
    assert notifications[1] == {"level": "error", "message": {"text": "worker crashed"}}


def test_several_reports_share_one_run_and_deduplicate_rules():
    first = Report(target="A.sol", findings=[_finding()])
    second = Report(target="B.sol", findings=[_finding(), _finding(bug_class=BugClass.ACCESS_CONTROL)])
    single = to_sarif(first, "src/A.sol")
    assert to_sarif([(first, "src/A.sol")]) == single

    run, = to_sarif([(first, "src/A.sol"), (second, "src/B file.sol")])["runs"]
    assert [rule["id"] for rule in run["tool"]["driver"]["rules"]] == ["reentrancy", "access_control"]
    assert [r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for r in run["results"]] == [
        "src/A.sol", "src/B%20file.sol", "src/B%20file.sol",
    ]
    assert run["results"][0] == single["runs"][0]["results"][0]


def test_example_report():
    sample_path = Path(__file__).resolve().parents[1] / "web" / "public" / "samples" / "broken.json"
    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    report = Report.model_validate(sample["report"])
    sarif = to_sarif(report, sample["filename"])

    run = sarif["runs"][0]
    assert len(run["results"]) == 8
    assert [r["id"] for r in run["tool"]["driver"]["rules"]] == [
        "reentrancy",
        "denial_of_service",
        "bad_randomness",
        "front_running",
        "accounting",
        "other",
    ]
    assert run["results"][-1]["level"] == "note"
    assert run["invocations"][0]["executionSuccessful"] is False
    levels = [n["level"] for n in run["invocations"][0]["toolExecutionNotifications"]]
    assert levels == ["warning"] * sum(not c.checked for c in report.coverage) + ["error"]


def test_cli_sarif_option(tmp_path, monkeypatch, capsys):
    sol = tmp_path / "my contract.sol"
    sol.write_text("contract C {}", encoding="utf-8")
    out_sarif = tmp_path / "out.sarif"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "cassandra_audit.agents.graph.audit",
        lambda path, chaos: Report(target=path.name, findings=[_finding()], models=["stub"]),
    )
    monkeypatch.setattr(sys, "argv", ["cassandra", str(sol), "--json", "--sarif", str(out_sarif)])
    runpy.run_module("cassandra_audit.agents", run_name="__main__")

    stdout = capsys.readouterr().out
    assert json.loads(stdout)["target"] == "my contract.sol"
    sarif = json.loads(out_sarif.read_text(encoding="utf-8"))
    assert sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == (
        "my%20contract.sol"
    )


def test_cli_sarif_failed_audit_and_outside_cwd(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    sol = outside / "café.sol"
    sol.write_text("contract C {}", encoding="utf-8")
    out_sarif = cwd / "failed.sarif"

    monkeypatch.chdir(cwd)
    monkeypatch.setattr(
        "cassandra_audit.agents.graph.audit",
        lambda path, chaos: Report(target=path.name, error="boom", models=["stub"]),
    )
    monkeypatch.setattr(sys, "argv", ["cassandra", str(sol), "--sarif", str(out_sarif)])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("cassandra_audit.agents", run_name="__main__")
    assert exc.value.code == 1

    sarif = json.loads(out_sarif.read_text(encoding="utf-8"))
    inv = sarif["runs"][0]["invocations"][0]
    assert inv["executionSuccessful"] is False
    assert inv["toolExecutionNotifications"][0]["level"] == "error"


@pytest.mark.parametrize("target", ["nope/out.sarif", "."])
def test_cli_sarif_bad_target_errors_before_audit(target, tmp_path, monkeypatch):
    sol = tmp_path / "C.sol"
    sol.write_text("contract C {}", encoding="utf-8")
    called = False

    def fail_if_called(path, chaos):
        nonlocal called
        called = True
        return Report(target=path.name)

    monkeypatch.setattr("cassandra_audit.agents.graph.audit", fail_if_called)
    monkeypatch.setattr(sys, "argv", ["cassandra", str(sol), "--sarif", str(tmp_path / target)])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("cassandra_audit.agents", run_name="__main__")
    assert exc.value.code == 2
    assert not called
    assert not (tmp_path / "nope").exists()


def test_cli_sarif_cannot_overwrite_a_skipped_contract(tmp_path, monkeypatch):
    source = "contract C { function f() public {} }"
    sol = tmp_path / "C.sol"
    sol.write_text(source, encoding="utf-8")
    skipped = tmp_path / "test"
    skipped.mkdir()
    target = skipped / "Test.SoL"
    target.write_text(source, encoding="utf-8")
    monkeypatch.setattr("cassandra_audit.agents.graph.audit", lambda *_: pytest.fail("audit was called"))

    for path in (sol, tmp_path):
        monkeypatch.setattr(sys, "argv", ["cassandra", str(path), "--yes", "--sarif", str(target)])
        with pytest.raises(SystemExit) as exc:
            runpy.run_module("cassandra_audit.agents", run_name="__main__")
        assert exc.value.code == 2
    assert target.read_text(encoding="utf-8") == source


def test_cli_sarif_cannot_overwrite_an_audited_contract(tmp_path, monkeypatch):
    source = "contract C { function f() public {} }"
    sol = tmp_path / "C.sol"
    sol.write_text(source, encoding="utf-8")
    (tmp_path / "A.sol").write_text(source, encoding="utf-8")
    alias = tmp_path / "out.sarif"
    alias.hardlink_to(sol)
    monkeypatch.setattr("cassandra_audit.agents.graph.audit", lambda *_: pytest.fail("audit was called"))

    for path, output in [(sol, sol), (tmp_path, alias)]:
        monkeypatch.setattr(sys, "argv", ["cassandra", str(path), "--yes", "--sarif", str(output)])
        with pytest.raises(SystemExit) as exc:
            runpy.run_module("cassandra_audit.agents", run_name="__main__")
        assert exc.value.code == 2
    assert sol.read_text(encoding="utf-8") == source
