import json
import re
import sys

import pytest

from cassandra_audit.evals import slither
from cassandra_audit.evals.__main__ import run_case
from cassandra_audit.evals.benchmark import (DATA, HINT, RAW, Case, Gold, functions, load_benchmark,
                                      sanitize)
from cassandra_audit.evals.score import score, wilson
from cassandra_audit.evals.slither import _finding, audit
from cassandra_audit.mcp_server.tools import satisfies
from cassandra_audit.schema import BugClass, Coverage, Finding, Report

B = BugClass
needs_data = pytest.mark.skipif(not (RAW / "vulnerabilities.json").exists(),
                                reason="run scripts/fetch_benchmark.py")
SOURCE = """/* @vulnerable_at_lines: 6 */
contract Reentrancy_demo {
    string a = "http://x"; // <yes> <report> REENTRANCY
    function Reentrancy_demo() {}
    function pay() public {
        msg.sender.call.value(1)();
    }
    function other() public {


        suicide(msg.sender);
    }
}
"""


def finding(bug=B.REENTRANCY, function="pay", lines=(), status="unconfirmed"):
    return Finding(contract="Item1", function=function, lines=list(lines), bug_class=bug,
                   severity="high", title="t", explanation="e", source="t", confidence=1, status=status)


@pytest.fixture
def cases(tmp_path):
    path = tmp_path / "a.sol"
    path.write_text(sanitize(SOURCE), encoding="utf-8")
    gold = [Gold(bug_class=B.REENTRANCY, lines=[6])]
    return [Case(id="bug", path=path, gold=gold), Case(id="bug2", path=path, gold=gold),
            Case(id="ok", path=path, gold=[]), Case(id="ok2", path=path, gold=[])]


def test_sanitize_keeps_lines_strings_and_builtins():
    clean = sanitize(SOURCE)
    assert clean.count("\n") == SOURCE.count("\n")
    assert '"http://x";' in clean and "suicide(msg.sender)" in clean
    assert "eentran" not in clean and "<yes>" not in clean and "vulnerable" not in clean
    assert functions(clean) == [("Item1", "constructor", 4, 4), ("Item1", "pay", 5, 7),
                                ("Item1", "other", 8, 12)]


def test_split_is_stratified_and_has_controls():
    entries = json.loads((DATA / "manifest.json").read_text("utf-8"))["cases"]
    assert len({e["id"] for e in entries}) == len(entries) == 157
    dev = [e for e in entries if e["split"] == "dev"]
    assert len(dev) == 20 and sum(not e["gold"] for e in entries) == 16
    assert len({g["bug_class"] for e in dev for g in e["gold"]}) == 9  # short_addresses has one case


@needs_data
def test_no_hint_survives(tmp_path, monkeypatch):
    monkeypatch.setattr("cassandra_audit.evals.benchmark.NEUTRAL", tmp_path)
    sources = {e["id"]: e for e in json.loads((DATA / "manifest.json").read_text("utf-8"))["cases"]}
    for case in load_benchmark("dev") + load_benchmark("test"):
        text = case.path.read_text("utf-8")
        entry = sources[case.id]
        raw = ((RAW if case.gold else DATA) / entry["source"]).read_text("utf-8")
        assert text.count("\n") == raw.count("\n")
        assert re.fullmatch(r"[0-9a-f]{10}\.sol", case.path.name)
        code = re.sub(r'"[^"\n]*"', "", text)
        assert "//" not in code and "/*" not in code
        assert not re.search(r"<yes>|<report>|@source|@vulnerable|@author", text)
        assert not [w for w in re.findall(r"[A-Za-z_$][\w$]*", text) if HINT.search(w)]
        lines = text.split("\n")
        assert all(lines[n - 1].strip() for g in case.gold for n in g.lines)


def test_score_counts_misses_crashes_and_rejections(cases):
    s = score(cases, {
        "bug": Report(target="", findings=[finding(lines=[7]), finding(B.ARITHMETIC, lines=[6])],
                      coverage=[Coverage(surface="x", checked=False)], input_tokens=3, seconds=2),
        # A crash is a miss even if it had found the bug before.
        "bug2": Report(target="", findings=[finding(lines=[6])], error="boom"),
        "ok": Report(target="", findings=[finding(status="rejected")]),
    })  # "ok2" has no report at all
    assert (s["recall_class"], s["recall_located"], s["errors"]) == (0.5, 0.5, 2)
    assert (s["clean_audited"], s["false_positive_rate"]) == (1, 0)
    assert (s["findings_matching_label"], s["findings_unlabelled"]) == (1, 1)
    assert s["precision_range"] == [0.5, 1.0] and s["uncovered_share"] == 0.75
    assert (s["input_tokens"], s["seconds_p95"]) == (3, 2)


@pytest.mark.parametrize("f, hit", [
    (finding(lines=[9]), True), (finding(lines=[11], function="other"), False),
    (finding(), True), (finding(function="Item1.pay(uint256)"), True)])
def test_location_is_three_lines_or_same_function(cases, f, hit):
    s = score(cases[:1], {"bug": Report(target="", findings=[f])})
    assert s["recall_class"] == 1 and s["recall_located"] == hit


def test_fresh_contracts_are_pairs_and_compile_labels_point_at_code():
    cases = load_benchmark("fresh")
    assert len(cases) == 16 and sum(bool(c.gold) for c in cases) == 8
    for c in cases:
        text = c.path.read_text(encoding="utf-8").splitlines()
        assert all("function" in text[g.lines[0] - 1] for g in c.gold)
        assert not any(w in "\n".join(text).lower() for w in ("vulnerab", "bug", "attack", "reentran"))


def test_wilson_known_value():
    assert wilson(8, 10) == [0.49, 0.943]
    assert wilson(0, 0) == [0.0, 1.0]


def test_crash_becomes_a_report(cases):
    def broken(path):
        raise RuntimeError("no compiler")
    assert run_case(broken, cases[0]).error == "RuntimeError: no compiler"


@pytest.mark.parametrize("pragma, version, ok", [
    ("^0.4.19", (0, 4, 26), True), ("^0.4.19", (0, 5, 0), False), ("0.4.25", (0, 4, 26), False),
    (">=0.4.22 <0.6.0", (0, 5, 17), True), (">=0.4.22 <0.6.0", (0, 6, 0), False),
    ("^0.4.0 || ^0.8.0", (0, 8, 1), True)])
def test_pragma(pragma, version, ok):
    assert satisfies(version, pragma) is ok


@pytest.mark.parametrize("pragma, expected", [
    ("0.4.0 - 0.6.0", "0.5.17"), ("0.8", "0.8.24"),
])
def test_slither_selects_compiler_using_solidity_pragma(tmp_path, monkeypatch, pragma, expected):
    monkeypatch.setattr(slither, "_available", lambda: [(0, 5, 17), (0, 8, 24), (0, 9, 0)])
    monkeypatch.setattr(slither.solc_select, "installed_versions", lambda: ["0.5.17", "0.8.24", "0.9.0"])
    monkeypatch.setattr(slither.solc_select, "artifact_path", lambda version: tmp_path / version)
    assert slither.solc_for(f"pragma solidity {pragma};") == tmp_path / expected
    source = f"// pragma solidity =0.9.0;\npragma /* compiler */ solidity {pragma};"
    assert slither.solc_for(source) == tmp_path / expected


def test_contract_wide_slither_result_is_not_a_location():
    f = _finding({"check": "locked-ether", "impact": "Medium", "confidence": "High", "description": "",
                  "elements": [{"type": "contract", "name": "A", "source_mapping": {"lines": [2, 3, 4]}}]})
    assert f.lines == [2] and f.bug_class == B.ACCOUNTING


@pytest.mark.live  # may download a compiler
@needs_data
def test_slither_finds_a_labelled_reentrancy():
    case = next(c for c in load_benchmark("dev") if c.gold and c.gold[0].bug_class == B.REENTRANCY)
    assert any(f.bug_class == B.REENTRANCY for f in audit(case.path).findings)


def test_damage_loses_only_the_functions_it_names():
    from cassandra_audit.agents.graph import function_bodies
    from cassandra_audit.evals.proof import FAULTS, damage
    source = "contract C {\nuint a;\nuint b;\n" + "".join(
        f"function f{i}() public {{\n    a = {i};\n    b = {i};\n}}\n" for i in range(4)) + "}\n"
    text = source.splitlines()
    for fault in FAULTS:
        shown, lost = damage(source, fault)
        shown = shown.splitlines()
        assert bool(lost) == (fault != "healthy")
        for name, lines in function_bodies(source):
            intact = [text[n - 1] for n in lines] == [shown[n - 1] if n <= len(shown) else ""
                                                      for n in lines]
            assert intact == (name not in lost), (fault, name)
        assert lost == ["C.state and inheritance"] or all(name != "C.state and inheritance" for name in lost)


def test_proof_experiment_scores_the_same_checks_under_each_rule(tmp_path, monkeypatch):
    from cassandra_audit.evals import proof
    from cassandra_audit.llm import Usage

    source = """contract C {
    function a() external returns (uint) {
        uint n = 1;
        return n;
    }
    function b() external {
        uint n = 2;
        state = n;
    }
    function c() external returns (uint) {
        uint n = 3;
        return n;
    }
}
"""
    cases = [Case(id=name, path=tmp_path / f"{name}.sol", gold=[]) for name in ("skip", "test")]
    for case in cases:
        case.path.write_text(source, encoding="utf-8")
    scans = []
    prompts = []

    def slither(path, *, workspace):
        assert (workspace / path).read_text(encoding="utf-8") == source
        scans.append(path)
        return {"ok": True, "effects": [
            {"kind": "return", "lines": [4]}, {"kind": "write", "lines": [8]}, {"kind": "return", "lines": [12]}]}

    def complete(prompt, output):
        prompts.append(prompt)
        if output is proof.ClaimResult:
            return output(findings=[], functions_checked=["a", "b", "c"]), Usage()
        checks = [proof.graph.Evidence(function=f, line=n, quote=source.splitlines()[n - 1], why="")
                  for f, n in (("a", 3), ("b", 7), ("c", 11))]
        if output is proof.graph.QuoteChecks:
            return output(checks=[]), Usage()
        return output(findings=[], checks=checks), Usage()

    out = tmp_path / "output.json"
    monkeypatch.setattr(proof, "load_benchmark", lambda split: cases)
    monkeypatch.setattr(proof.tools, "slither", slither)
    monkeypatch.setattr(proof, "complete", complete)
    monkeypatch.setattr(sys, "argv", ["proof", "--contracts", "1", "--skip", "1", "--repeat", "2",
                                     "--arms", "claim,proof,effects", "--faults", "partial", "--out", str(out)])
    proof.main()
    rows = json.loads(out.read_text(encoding="utf-8"))["runs"]
    assert scans == ["test.sol"]
    assert [(r["arm"], r["run"], r["case"]) for r in rows] == [
        (arm, run, "test") for arm in proof.ARMS for run in (1, 2)]
    assert sum(proof.PROOF_RULE in p for p in prompts) == 2
    assert sum(proof.graph.PROOF_RULE in p for p in prompts) == 4  # each run asks again for b and c
    assert all("state = n;" not in p for p in prompts)
    for row in rows[-2:]:
        assert row["falsely_checked"] == []
        assert row["passed_one_quote"] == ["C.b", "C.c"]
        assert row["passed_calls_writes"] == ["C.c"] and row["passed_previous"] == []
        assert row["intact_not_checked"] == ["C.a"]
        assert row["intact_not_checked_one_quote"] == row["intact_not_checked_calls_writes"] == []
        assert row["checks"][0] == {"function": "a", "line": 3}

    state = "contract C {\n    uint a;\n    uint b;\n    uint c;\n    function f() external {\n        a = 1;\n    }\n}\n"
    shown, damaged = proof.damage(state, "declarations")
    assert shown.splitlines()[:5] == ["contract C {", "    uint a;", "", "", "    function f() external {"]
    assert damaged == ["C.state and inheritance"]
    first = proof.graph.Evidence(function=damaged[0], line=2, quote="uint a;", why="")
    assert proof.previous_rule([first], state, []) == set(damaged) and not proof.graph.proven([first], state, [])

    monkeypatch.setattr(proof.tools, "slither", lambda *a, **kw: {"ok": True, "effects": None})
    with pytest.raises(SystemExit, match="1"):
        proof.main()
    assert len(prompts) == 8  # the two new-rule runs ask again for b and c


def test_real_match_counts_notes_apart(monkeypatch):
    from cassandra_audit.evals import real

    finding = {"contract": "A", "function": "f", "bug_class": "other", "severity": "high", "title": "t",
               "explanation": "e", "source": "s", "confidence": 1}
    report = Report(target="x", findings=[{**finding, "status": s} for s in ("rejected", "note", "unconfirmed")])
    for same, expected in (([], "missed"), ([0], "note"), ([0, 1], "found"), ([7, -1], "missed")):
        monkeypatch.setattr(real, "complete", lambda *_, same=same: (real.Match(reason="", same=same), None))
        assert real.match("bug", report)["result"] == expected
    assert real.match("bug", Report(target="x"))["result"] == "missed"


def test_real_summary_counts_failed_buggy_audits_as_misses():
    from cassandra_audit.evals import real

    cases = [{"id": name, "bugs": [{"id": "1"}, {"id": "2"}]} for name in ("ok", "failed", "skipped")]
    record = {"reports": {}, "matches": {}}
    for version in ("buggy", "fixed"):
        for name in ("ok", "failed"):
            key = f"{name}/{version}"
            record["reports"][key] = Report(target=key, error="boom" if name == "failed" else "").model_dump()
        record["matches"][f"ok/{version}/1"] = {"result": "found"}
        record["matches"][f"ok/{version}/2"] = {"result": "missed"}
    scores = real.summary(cases, record)
    assert (scores["buggy"]["bugs"], scores["buggy"]["reported_ci95"]) == (4, wilson(1, 4))
    assert (scores["fixed"]["bugs"], scores["fixed"]["reported_ci95"]) == (2, wilson(1, 2))


def test_real_resumes_matching_without_repeating_audit(tmp_path, monkeypatch):
    from cassandra_audit.evals import real

    data = tmp_path / "data/real"
    data.mkdir(parents=True)
    (data / "manifest.json").write_text(json.dumps({"commit": "test", "cases": [
        {"id": "case", "lines": 1, "audit": "audit", "bugs": [{"id": "1"}, {"id": "2"}]},
    ]}), encoding="utf-8")
    (tmp_path / "results").mkdir()
    out = tmp_path / "results/cassandra-real.json"
    case = tmp_path / "cases/case/buggy"
    case.mkdir(parents=True)
    (case / "A.sol").touch()
    findings = tmp_path / "audit/findings"
    findings.mkdir(parents=True)
    for bug in ("1", "2"):
        (findings / f"{bug}.md").write_text(bug, encoding="utf-8")
    audits, matches = [], []

    def run_case(audit, case):
        audits.append(case.id)
        return Report(target=case.id)

    def match(bug, report):
        assert report.target in json.loads(out.read_text("utf-8"))["reports"]
        matches.append(bug)
        if matches == ["1", "2"]:
            raise RuntimeError("matching failed")
        return {"result": "missed"}

    monkeypatch.setattr(real, "ROOT", tmp_path)
    monkeypatch.setattr(real, "CACHE", tmp_path)
    monkeypatch.setattr(real, "FINDINGS", tmp_path)
    monkeypatch.setattr(real, "git", lambda *args: "test")
    monkeypatch.setattr(real, "run_case", run_case)
    monkeypatch.setattr(real, "match", match)
    monkeypatch.setattr(sys, "argv", ["real", "--versions", "buggy"])

    real.main()
    assert set(json.loads(out.read_text("utf-8"))["matches"]) == {"case/buggy/1"}
    real.main()
    assert audits == ["case/buggy"] and matches == ["1", "2", "2"]
    assert set(json.loads(out.read_text("utf-8"))["matches"]) == {"case/buggy/1", "case/buggy/2"}
