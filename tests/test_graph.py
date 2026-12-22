from types import SimpleNamespace

import pytest

from sentinel.agents import graph
from sentinel.llm import Usage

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
    monkeypatch.setattr("sentinel.rag.search", lambda q, k, rerank: [SimpleNamespace(id="SWC-107")])
    return path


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
        return graph.WorkerResult(findings=[bug, bug], functions_checked=graph.list_functions(VAULT)
                                  ), Usage(input_tokens=1, output_tokens=1)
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
    monkeypatch.setattr("sentinel.rag.search", search)
    r = graph.audit(vault)
    assert unchecked(r) == {"slither", "references"} and len(r.findings) == 2


def test_citations(vault):
    assert graph.audit(vault).findings[0].references == ["SWC-107"]
