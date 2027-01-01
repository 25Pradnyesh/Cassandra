"""Real audited projects: what does the review of connected contracts add to auditing each file?

uv run python -m cassandra_audit.evals.cross [--jobs J] [--versions buggy fixed]

Needs the data of evals/real.py. Only projects where the audited file is linked to another file are used.
"""

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from cassandra_audit.agents import cross
from cassandra_audit.evals.__main__ import save
from cassandra_audit.evals.benchmark import ROOT
from cassandra_audit.evals.real import CACHE, FINDINGS, match
from cassandra_audit.project import audit_files

OUT = ROOT / "results/cross.json"


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m cassandra_audit.evals.cross")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--versions", nargs="+", choices=["buggy", "fixed"], default=["buggy", "fixed"])
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    model = f"{os.getenv('CASSANDRA_MODEL', 'gpt-6.2-sol')} effort={os.getenv('CASSANDRA_EFFORT', 'medium')}"
    record = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"model": model, "rows": {}}
    if record["model"] != model:
        p.error(f"{OUT.name} was made with {record['model']}")

    def one(job):
        case, version = job
        key, root = f"{case['id']}/{version}", CACHE / "projects" / case["id"] / version
        files, _ = audit_files(root)
        names = {f.relative_to(root).as_posix(): f.read_text(encoding="utf-8", errors="replace") for f in files}
        linked = {n for pair in cross._connections(names, root) for n in pair}
        if key in record["rows"] or not any(f"/{case['file']}".endswith(f"/{n}") for n in linked):
            return key, None
        report = cross.review(files, root)
        report.target = key
        for c in report.coverage:
            c.evidence = []  # quoted code has no clear license
        row = {"files": len(files), "report": report.model_dump(mode="json"), "bugs": {}}
        for bug in case["bugs"] if not report.error else []:
            text = (FINDINGS / case["audit"] / "findings" / f"{bug['id']}.md").read_text("utf-8")[:8000]
            row["bugs"][bug["id"]] = match(text, report)
        for f in row["report"]["findings"]:
            f["explanation"] = f["explanation"].partition("\n\nRelated code in ")[0]
        return key, row

    cases = json.loads((ROOT / "data/real/manifest.json").read_text("utf-8"))["cases"]
    with ThreadPoolExecutor(args.jobs) as pool:
        for key, row in pool.map(one, [(c, v) for c in cases for v in args.versions]):
            if row and not row["report"]["error"]:
                record["rows"][key] = row
                save(OUT, record)
            if row:
                print(key, len(row["report"]["findings"]), "findings", row["report"]["error"][:200],
                      {b: r["result"] for b, r in row["bugs"].items()}, flush=True)


if __name__ == "__main__":
    main()
