from types import SimpleNamespace

import pytest

from cassandra_audit.agents import graph
from cassandra_audit.evals.benchmark import Case
from cassandra_audit.evals.score import score
from cassandra_audit.llm import Usage

VAULT = """pragma solidity ^0.8.0;
// function commented() public {}
interface IERC { function x() external; }
contract Vault {
    mapping(address => uint) balances;
    constructor() {}
    function deposit() external payable { balances[msg.sender] += msg.value; }
    function withdraw() external {
        (bool ok,) = msg.sender.call{value: balances[msg.sender]}("");
        require(ok);
        balances[msg.sender] = 0;
    }
    receive() external payable {}
}
"""


@pytest.fixture
def vault(tmp_path, monkeypatch):
    path = tmp_path / "Vault.sol"
    path.write_text(VAULT)
    monkeypatch.setattr(graph, "complete", fake_llm())

    async def slither(path):
        return {"ok": True, "findings": []}

    monkeypatch.setattr(graph, "_slither_over_mcp", slither)
    monkeypatch.setattr("cassandra_audit.rag.search", lambda q, k, rerank: [SimpleNamespace(id="SWC-107")])
    return path


def quotes(source):
    text = source.splitlines()
    return [graph.Evidence(function=name, line=lines[-1], quote=text[lines[-1] - 1], why="w")
            for name, lines in graph.function_bodies(source)]


def fake_llm(verdicts=(), broken=(), calls=None):
    def complete(prompt, output, timeout=0):
        if calls is not None:
            calls.append(output)
        if output in broken:
            raise RuntimeError("model down")
        if output is graph.Plan:
            return graph.Plan(assignments=[]), Usage(input_tokens=1, output_tokens=1)
        if output is graph.Judgement:
            return graph.Judgement(verdicts=list(verdicts)), Usage(input_tokens=1, output_tokens=1)
        bug = graph.RawFinding(function="Vault.withdraw", lines=[9, 999], bug_class="reentrancy",
                               severity="high", title="t", explanation="e", confidence=2)
        return graph.WorkerResult(findings=[bug, bug], checks=quotes(VAULT)), Usage(input_tokens=1, output_tokens=1)
    return complete


def unchecked(report):
    return {c.surface for c in report.coverage if not c.checked}


def test_list_functions():
    assert graph.list_functions(VAULT) == [
        "Vault.constructor", "Vault.deposit", "Vault.withdraw", "Vault.receive"]


def test_clean_run(vault):
    r = graph.audit(vault)
    assert unchecked(r) == set()
    assert {c.surface for c in r.coverage} == set(graph.BugClass) - {"other"}
    assert [f.lines for f in r.findings] == [[9], [9]]  # out-of-range line and off-topic workers dropped
    assert r.input_tokens == 7


def test_one_failure_is_retried(vault):
    r = graph.audit(vault, {"reentrancy": 1})
    assert unchecked(r) == set() and len(r.findings) == 2


def test_dead_worker_is_reported_and_others_finish(vault):
    r = graph.audit(vault, {"manipulation": 9})
    assert unchecked(r) == {"price_oracle", "front_running", "bad_randomness", "time_manipulation"}
    assert len(r.findings) == 2
    assert "injected failure" in next(c.reason for c in r.coverage if not c.checked)


def test_judge_dedupes_but_never_loses_a_bug(vault, monkeypatch):
    v = lambda i, d: graph.Verdict(index=i, keep=True, duplicate_of=d, reason="same")  # noqa: E731
    monkeypatch.setattr(graph, "complete", fake_llm([v(0, None), v(1, 0)]))
    assert [f.status for f in graph.audit(vault).findings] == ["unconfirmed", "rejected"]
    monkeypatch.setattr(graph, "complete", fake_llm([v(0, 1), v(1, 0)]))  # circular
    assert "rejected" not in [f.status for f in graph.audit(vault).findings]


def test_planner_and_judge_down(vault, monkeypatch):
    monkeypatch.setattr(graph, "complete", fake_llm(broken=(graph.Plan, graph.Judgement)))
    r = graph.audit(vault)
    assert unchecked(r) == {"judge"} and len(r.findings) == 2


def test_judge_runs_once_after_late_failure(vault, monkeypatch):
    calls = []
    monkeypatch.setattr(graph, "complete", fake_llm(calls=calls))
    r = graph.audit(vault, {"manipulation": 9})
    assert calls.count(graph.Judgement) == 1
    assert len(unchecked(r)) == 4


def test_every_worker_dead(vault):
    r = graph.audit(vault, dict.fromkeys(graph.WORKERS, 9))
    assert unchecked(r) == set(graph.BugClass) - {"other"} and r.findings == []


def test_slither_and_rag_down(vault, monkeypatch):
    async def slither(path):
        return {"ok": False, "message": "no solc"}

    def search(*args, **kwargs):
        raise RuntimeError("no index")

    monkeypatch.setattr(graph, "_slither_over_mcp", slither)
    monkeypatch.setattr("cassandra_audit.rag.search", search)
    r = graph.audit(vault)
    assert unchecked(r) == {"slither", "references"} and len(r.findings) == 2


def test_citations(vault):
    assert graph.audit(vault).findings[0].references == ["SWC-107"]


OVERLOADED = """contract C {
    function a() external { x = 1; }  // note
    function b(uint v)
        external
    {
        x = 0;
        x = v;
    }
    function a(uint v) external {
        x = v;
    }
    function empty() external {}
}
"""


def test_function_bodies_finds_code_lines():
    assert graph.function_bodies(OVERLOADED) == [
        ("C.a", [2]), ("C.b", [6, 7]), ("C.a", [10]), ("C.empty", [12])]


def test_proof_needs_a_real_line_from_every_body():
    def check(function, line, quote):
        return graph.Evidence(function=function, line=line, quote=quote, why="")

    def names(*checks):
        return list(graph.proven(list(checks), OVERLOADED))

    assert names(*quotes(OVERLOADED)) == ["C.a", "C.b", "C.empty"]
    assert names(check("C.b", 7, " x  = v; ")) == ["C.b"]
    assert names(check("C.a", 2, "function a() external { x = 1; }")) == []  # other body unproven
    assert names(check("C.b", 7, "x = v")) == []  # part of a line
    assert names(check("C.b", 10, "x = v;")) == []  # same text, but in another function
    assert names(check("C.b", 3, "function b(uint v)")) == []  # header only
    assert names(check("C.b", 999, "x = v;"), check("C.b", 7, "")) == []


def test_agent_that_never_saw_the_code_is_not_proven(vault, monkeypatch):
    def bluff(prompt, output, timeout=0):
        result, usage = fake_llm()(prompt, output)
        if output is graph.WorkerResult:
            for c in result.checks:
                if c.function == "Vault.withdraw":
                    c.quote = "require(!locked);"
        return result, usage

    monkeypatch.setattr(graph, "complete", bluff)
    gaps = [c for c in graph.audit(vault).coverage if not c.checked]
    assert gaps and all(c.claimed and c.functions == ["Vault.withdraw"] for c in gaps)


def audit_with(tmp_path, monkeypatch, source, finding=None, broken=()):
    def complete(prompt, output, timeout=0):
        if output is graph.WorkerResult and output not in broken:
            return graph.WorkerResult(findings=[finding] if finding else [],
                                      checks=quotes(source)), Usage()
        return fake_llm(broken=broken)(prompt, output)

    path = tmp_path / "A.sol"
    path.write_text(source)
    monkeypatch.setattr(graph, "complete", complete)
    return graph.audit(path)


GUARDED = """import {Base} from './Base.sol';
contract A is Base {
    modifier onlyOwner {
        require(tx.origin == owner);
        _;
    }
    function f() public onlyOwner { x = 1; }
}
"""


@pytest.mark.parametrize("name, kept", [
    ("A.f", ("A", "f")), ("f", ("A", "f")), ("A.f(uint256)", ("A", "f")),
    ("A.onlyOwner", ("A", "onlyOwner")), ("Base.die", ("Base", "die"))])
def test_a_finding_is_kept_however_it_is_named(vault, tmp_path, monkeypatch, name, kept):
    bug = graph.RawFinding(function=name, lines=[4], bug_class="access_control", severity="high",
                           title="t", explanation="e", confidence=1)
    r = audit_with(tmp_path, monkeypatch, GUARDED, bug)
    assert {(f.contract, f.function) for f in r.findings} == {kept}


def test_modifiers_are_checked_and_imports_are_a_gap(vault, tmp_path, monkeypatch):
    r = audit_with(tmp_path, monkeypatch, GUARDED)
    assert not r.error
    assert all(c.functions == ["A.onlyOwner", "A.f"] for c in r.coverage if c.checked)
    gap, = [c for c in r.coverage if not c.checked]
    assert gap.surface == "imported files" and "./Base.sol" in gap.reason


def test_file_with_only_imports_still_names_them(tmp_path):
    path = tmp_path / "A.sol"
    path.write_text('import "./Base.sol";')
    assert "imported files" in unchecked(graph.audit(path))


@pytest.mark.parametrize("broken", [graph.Plan, graph.WorkerResult])
def test_failed_agent_is_an_error_not_a_clean_result(vault, tmp_path, monkeypatch, broken):
    r = audit_with(tmp_path, monkeypatch, GUARDED, broken=(broken,))
    assert "model down" in r.error
    case = Case(id="c", path=tmp_path / "A.sol", gold=[])
    s = score([case], {"c": r})
    assert (s["errors"], s["clean_audited"], s["false_positive_rate"]) == (1, 0, None)
