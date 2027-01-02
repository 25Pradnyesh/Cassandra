"""Fill web/src/data/results.json from results/*.json, so the site never holds a typed-in score."""

import json
from pathlib import Path

from cassandra_audit.evals.benchmark import load_benchmark
from cassandra_audit.evals.score import score
from cassandra_audit.schema import Report

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "web/src/data/results.json"


def row(cases, reports: dict[str, Report]) -> dict:
    s = score(cases, reports)
    per_class = s["per_class"].values()
    return {"found": sum(r["class"] for r in per_class), "labels": sum(r["n"] for r in per_class),
            "recall": s["recall_class"], "ci95": s["recall_class_ci95"],
            "cleanFlagged": s["clean_flagged"], "clean": s["clean_audited"], "errors": s["errors"]}


def merged(a: Report, b: Report) -> Report:
    active = [f for r in (a, b) if not r.error for f in r.findings if f.status != "rejected"]
    return Report(target=a.target, findings=active, error=a.error and b.error)


def main() -> None:
    site = json.loads(SITE.read_text(encoding="utf-8"))
    rows: dict[str, dict] = {"Slither": {}, "Cassandra": {}, "Both together": {}}
    for split in ("dev", "fresh", "test", "holdout"):
        cases, found = load_benchmark(split), {}
        for name in ("slither", "cassandra"):
            path = ROOT / f"results/{name}-{split}.json"
            if path.exists():
                raw = json.loads(path.read_text(encoding="utf-8"))["reports"]
                if len(raw) == len(cases):
                    found[name] = {k: Report.model_validate(v) for k, v in raw.items()}
                    rows[name.capitalize()][split] = row(cases, found[name])
        if len(found) == 2:
            rows["Both together"][split] = row(cases, {
                c.id: merged(found["slither"][c.id], found["cassandra"][c.id]) for c in cases})
    # The current version has six agents. The splits above were run with five.
    for key, split, file in (("dev", "dev", "cassandra-dev-six-agents"), ("logic", "logic", "cassandra-logic"),
                             ("slitherLogic", "logic", "slither-logic"),
                             ("holdout", "holdout", "cassandra-holdout-six-agents"),
                             ("holdout2", "holdout2", "cassandra-holdout2"),
                             ("slitherHoldout2", "holdout2", "slither-holdout2")):
        raw = json.loads((ROOT / f"results/{file}.json").read_text(encoding="utf-8"))["reports"]
        cases, reports = load_benchmark(split), {k: Report.model_validate(v) for k, v in raw.items()}
        site["detection"]["sixAgents"][key] = row(cases, reports)
    for r in reports.values():
        r.findings = [f for f in r.findings if f.severity != "low"]
    site["detection"]["sixAgents"]["slitherHoldout2NoLow"] = row(cases, reports)
    site["detection"]["auditors"] = [{"name": n, "splits": s} for n, s in rows.items()]
    SITE.write_text(json.dumps(site, indent=2) + "\n", encoding="utf-8", newline="\n")
    for name, splits in rows.items():
        for split, r in splits.items():
            print(f"{name:14} {split:6} {r['found']}/{r['labels']} {r['ci95']} "
                  f"clean flagged {r['cleanFlagged']}/{r['clean']} errors {r['errors']}")


if __name__ == "__main__":
    main()
