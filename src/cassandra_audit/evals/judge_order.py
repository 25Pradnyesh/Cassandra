"""Measure judge order sensitivity against a same-order repeat."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cassandra_audit.agents import graph
from cassandra_audit.evals.benchmark import Case, load_benchmark
from cassandra_audit.evals.score import wilson
from cassandra_audit.schema import Finding

RESULTS = Path("results")
ARMS = ("listed", "same_order_again", "reversed")
JUDGE = "\nJudge: "
CHANGES = ("changed_status", "changed_bug", "duplicate_status_changes", "duplicate_bug_changes")
TOKENS = ("input_tokens", "output_tokens")


def select_cases(limit: int) -> list[tuple[str, Case, list[Finding]]]:
    candidates = []
    for split in ("fresh", "holdout"):
        saved = json.loads((RESULTS / f"cassandra-{split}.json").read_text(encoding="utf-8"))
        for case in load_benchmark(split):
            report = saved["reports"].get(case.id)
            if report and report["findings"]:
                findings = [Finding.model_validate({**f, "explanation": f["explanation"].split(JUDGE, 1)[0],
                                                    "references": [], "status": "unreviewed"})
                            for f in report["findings"]]
                candidates.append((split, case, findings))
    selected = []
    large = False
    for job in sorted(candidates, key=lambda j: (-len(j[2]), j[0], j[1].id)):
        if len(selected) == limit:
            break
        if len(job[2]) > 15:
            if large:
                continue
            large = True
        selected.append(job)
    return selected


def judge(source: str, raw: dict[int, Finding]) -> dict:
    try:
        out = graph.judge({"source": source, "raw": list(raw.values()), "alerts": []})
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"[:300]}
    row = {key: sum(getattr(u, key) for u in out.get("usage", [])) for key in TOKENS}
    # Judge preserves input order, so IDs travel with findings even when their text is identical.
    verdicts = dict(zip(raw, out["findings"], strict=True))
    missing = sum(f.status == "unreviewed" for f in verdicts.values())
    if missing:
        return {**row, "error": f"judge omitted {missing} verdicts"}
    return {**row, "verdicts": {i: {"status": f.status, "reason": f.explanation.partition(JUDGE)[2]}
                                for i, f in verdicts.items()}}


def compare(first: dict, other: dict) -> dict:
    counts = dict.fromkeys(("findings_compared", *CHANGES), 0)
    if "error" in first or "error" in other:
        return {**counts, "errors": 1}
    for i, a in first["verdicts"].items():
        b = other["verdicts"][i]
        status = a["status"] != b["status"]
        bug = (a["status"] == "unconfirmed") != (b["status"] == "unconfirmed")
        duplicate = any(v["reason"].startswith("Same root cause as") for v in (a, b))
        counts["findings_compared"] += 1
        counts["changed_status"] += status
        counts["changed_bug"] += bug
        counts["duplicate_status_changes"] += status and duplicate
        counts["duplicate_bug_changes"] += bug and duplicate
    return {**counts, "errors": 0}


def run(job: tuple[str, Case, list[Finding]]) -> dict:
    split, case, findings = job
    source = case.path.read_text(encoding="utf-8")
    raw = dict(enumerate(findings))
    calls = {arm: judge(source, order) for arm, order in zip(
        ARMS, (raw, raw, dict(reversed(raw.items()))), strict=True)}
    return {"split": split, "case": case.id, "findings": len(findings), "calls": calls,
            "comparisons": {arm: compare(calls["listed"], calls[arm]) for arm in ARMS[1:]}}


def summarize(rows: list[dict]) -> dict:
    table = {}
    for arm in ARMS[1:]:
        counts = {key: sum(r["comparisons"][arm][key] for r in rows)
                  for key in ("findings_compared", *CHANGES, "errors")}
        table[arm] = {**counts,
                      **{f"{key}_ci95": wilson(counts[key], counts["findings_compared"]) for key in CHANGES},
                      **{key: sum(r["calls"][a].get(key, 0) for r in rows for a in ("listed", arm))
                         for key in TOKENS}}
    return table


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--cases", type=int, default=8)
    args = p.parse_args()
    if args.jobs < 1 or args.cases < 1:
        p.error("--jobs and --cases must be positive")

    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(run, select_cases(args.cases)))
    table = summarize(rows)
    calls = [call for row in rows for call in row["calls"].values()]
    errors = sum("error" in call for call in calls)
    totals = {key: sum(call.get(key, 0) for call in calls) for key in TOKENS}
    (RESULTS / "judge-order.json").write_text(json.dumps({
        "model": os.getenv("CASSANDRA_MODEL", "gpt-6.2-sol"),
        "effort": os.getenv("CASSANDRA_EFFORT", "medium"), "summary": table,
        "errors": errors, **totals, "runs": rows}, indent=1) + "\n", encoding="utf-8", newline="\n")

    print(f"{'comparison':<18}{'findings':>9}{'status flips':>14}{'bug flips':>12}"
          f"{'duplicate flips':>17}{'errors':>8}")
    for arm, row in table.items():
        print(f"{arm.replace('_', ' '):<18}{row['findings_compared']:>9}{row['changed_status']:>14}"
              f"{row['changed_bug']:>12}{row['duplicate_status_changes']:>17}{row['errors']:>8}")
    print(f"{errors} call errors, {totals['input_tokens']} input tokens, {totals['output_tokens']} output tokens")


if __name__ == "__main__":
    main()
