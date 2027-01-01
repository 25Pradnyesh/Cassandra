"""uv run python -m cassandra_audit.evals --auditor slither|cassandra --split dev|test|fresh|holdout|holdout2"""

import argparse
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from cassandra_audit.evals.benchmark import DATA, ROOT, Case, load_benchmark
from cassandra_audit.evals.score import score, unlabelled
from cassandra_audit.schema import Report


def load_auditor(name: str) -> tuple[Callable[[Path], Report], str]:
    if name == "slither":
        from cassandra_audit.evals.slither import audit
        return audit, f"slither {version('slither-analyzer')}"
    from cassandra_audit.agents.graph import audit
    # Same defaults as cassandra_audit.llm, which does not export them.
    return audit, (f"{os.getenv('CASSANDRA_MODEL', 'gpt-6.2-sol')} "
                   f"effort={os.getenv('CASSANDRA_EFFORT', 'medium')}")


def run_case(auditor: Callable[[Path], Report], case: Case) -> Report:
    start = time.perf_counter()
    try:
        report = auditor(case.path)
    except Exception as e:  # a crash is a result: it is scored as a miss
        report = Report(target=str(case.path), error=f"{type(e).__name__}: {e}"[:800])
    report.seconds = time.perf_counter() - start  # one clock for every auditor
    return report


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True).stdout.strip()


def save(path: Path, record: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=1), encoding="utf-8", newline="\n")
    for attempt in range(50):
        try:
            tmp.replace(path)
            return
        except PermissionError:  # Windows: an indexer or virus scanner holds the file briefly
            if attempt == 49:
                raise
            time.sleep(0.1)


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m cassandra_audit.evals")
    p.add_argument("--auditor", choices=["slither", "cassandra"], required=True)
    p.add_argument("--split", choices=["dev", "test", "fresh", "holdout", "holdout2", "logic"], default="dev")
    p.add_argument("--limit", type=int, help="first N cases; saved to a separate -limitN file")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--resume", action="store_true", help="keep finished cases, rerun errors")
    p.add_argument("--judge", type=int, default=0, metavar="N",
                   help="ask the LLM about N unlabelled findings, plus 10 calls to check the judge")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # an error text must not stop a paid run

    cases = load_benchmark(args.split)[:args.limit]
    auditor, model = load_auditor(args.auditor)
    suffix = f"-limit{args.limit}" if args.limit else ""
    out = ROOT / "results" / f"{args.auditor}-{args.split}{suffix}.json"
    out.parent.mkdir(exist_ok=True)
    record = {"auditor": args.auditor, "split": args.split, "model": model,
              "git_commit": git("rev-parse", "HEAD"),
              "uncommitted_changes": bool(git("status", "--porcelain", "--", "src", "data")),
              "dataset_commit": json.loads((DATA / "manifest.json").read_text("utf-8"))["commit"],
              "date": datetime.now(UTC).isoformat(timespec="seconds"), "jobs": args.jobs}
    reports: dict[str, Report] = {}
    old: dict = {}
    if args.resume and out.exists():
        old = json.loads(out.read_text("utf-8"))
        for key in ("model", "git_commit", "dataset_commit"):
            if old[key] != record[key]:
                p.error(f"cannot resume: {key} was {old[key]}, now {record[key]}")
        reports = {k: r for k, v in old["reports"].items() if not (r := Report.model_validate(v)).error}

    todo = [c for c in cases if c.id not in reports]
    with ThreadPoolExecutor(args.jobs) as pool:
        jobs = {pool.submit(run_case, auditor, c): c for c in todo}
        for i, job in enumerate(as_completed(jobs), 1):
            case, report = jobs[job], job.result()
            report.target = case.id  # keep local paths out of committed results
            reports[case.id] = report
            save(out, {**record, "reports": {k: r.model_dump(mode="json") for k, r in reports.items()}})
            print(f"[{i}/{len(todo)}] {case.id} {len(report.findings)} findings "
                  f"{report.seconds:.1f}s {report.error[:200]}", flush=True)

    record["scores"] = score(cases, reports)
    if args.judge:
        from cassandra_audit.evals.judge import judge
        record["judge"] = judge(cases, unlabelled(cases, reports), args.judge)
    elif not todo and "judge" in old:  # rescoring must not throw away paid-for LLM answers
        record["judge"] = old["judge"]
    save(out, {**record, "reports": {c.id: reports[c.id].model_dump(mode="json") for c in cases}})
    print(json.dumps({k: record[k] for k in ("scores", "judge") if k in record}, indent=1))
    print(f"saved {out}")

    os.environ.setdefault("WANDB_MODE", "offline")
    import wandb
    with wandb.init(project="cassandra-evals", name=f"{out.stem}", dir=ROOT, config=record) as run:
        run.log(record["scores"])


if __name__ == "__main__":
    main()
