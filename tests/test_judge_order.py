import json
import re

import pytest

from cassandra_audit.agents import graph
from cassandra_audit.evals import judge_order
from cassandra_audit.evals.benchmark import Case
from cassandra_audit.llm import Usage
from cassandra_audit.schema import Finding


@pytest.fixture
def job(tmp_path):
    path = tmp_path / "Vault.sol"
    path.write_text("contract Vault {}\n", encoding="utf-8")
    findings = [Finding(contract="Vault", function="f", bug_class="other", severity="low",
                        title=title, explanation="Look here.", source="slither", confidence=0.5)
                for title in ("A", "B")]
    return "fresh", Case(id="vault", path=path, gold=[]), findings


@pytest.mark.parametrize("by_position, duplicate, flips", [(False, False, 0), (True, False, 2), (False, True, 2)])
def test_order(job, monkeypatch, by_position, duplicate, flips):
    orders = []

    def complete(prompt, output):
        titles = [json.loads(line)["title"] for line in re.findall(r"^\[\d+\] (.+)$", prompt, re.M)]
        orders.append(titles)
        return output(verdicts=[graph.Verdict(
            index=i, ruling="wrong" if (i == 0 if by_position else title == "A" and not duplicate) else "bug",
            duplicate_of=0 if duplicate and i == 1 else None, reason="Checked.")
            for i, title in enumerate(titles)]), Usage(input_tokens=10, output_tokens=2)

    monkeypatch.setattr(graph, "complete", complete)
    table = judge_order.summarize([judge_order.run(job)])
    assert orders == [["A", "B"], ["A", "B"], ["B", "A"]]
    assert table["same_order_again"]["changed_status"] == 0
    assert table["same_order_again"]["changed_bug"] == 0
    row = table["reversed"]
    assert row["findings_compared"] == 2
    assert row["changed_status"] == row["changed_bug"] == flips
    assert row["changed_bug_ci95"] == judge_order.wilson(flips, 2)
    assert row["duplicate_status_changes"] == row["duplicate_bug_changes"] == (flips if duplicate else 0)
    assert (row["errors"], row["input_tokens"], row["output_tokens"]) == (0, 20, 4)


@pytest.mark.parametrize("missing", [False, True])
def test_error_is_counted(job, monkeypatch, missing):
    calls = 0

    def complete(prompt, output):
        nonlocal calls
        calls += 1
        if calls == 2:
            if missing:
                return output(verdicts=[]), Usage(input_tokens=10)
            raise RuntimeError("judge down")
        return output(verdicts=[graph.Verdict(index=i, ruling="bug", duplicate_of=None, reason="Checked.")
                                for i in range(2)]), Usage(input_tokens=10)

    monkeypatch.setattr(graph, "complete", complete)
    result = judge_order.run(job)
    table = judge_order.summarize([result])
    repeat = table["same_order_again"]
    assert repeat["errors"] == 1
    assert repeat["findings_compared"] == 0
    assert repeat["input_tokens"] == (20 if missing else 10)
    assert table["reversed"]["findings_compared"] == 2
    assert "error" in result["calls"]["same_order_again"]


def test_saved_cases(job, tmp_path, monkeypatch):
    _, case, findings = job
    finding = {**findings[0].model_dump(mode="json"), "references": ["ref"], "status": "rejected",
               "explanation": "Look here.\nJudge: Checked."}
    sizes = {"fresh": {"z": 17, "b": 8, "a": 8}, "holdout": {"c": 18, "d": 0}}
    for split, cases in sizes.items():
        (tmp_path / f"cassandra-{split}.json").write_text(json.dumps({
            "reports": {name: {"findings": [finding] * n} for name, n in cases.items()}}), encoding="utf-8")
    monkeypatch.setattr(judge_order, "RESULTS", tmp_path)
    monkeypatch.setattr(judge_order, "load_benchmark", lambda split: [
        case.model_copy(update={"id": name}) for name in sizes[split]])

    jobs = judge_order.select_cases(8)
    assert [c.id for _, c, _ in jobs] == ["c", "a", "b"]
    assert judge_order.select_cases(1) == jobs[:1]
    assert all(f.explanation == "Look here." and f.references == [] and f.status == "unreviewed"
               for _, _, findings in jobs for f in findings)
