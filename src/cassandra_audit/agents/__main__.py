"""uv run cassandra audit contract.sol [--break worker=N]"""

import argparse
import json
import sys
from pathlib import Path

from cassandra_audit.agents.graph import WORKERS, audit
from cassandra_audit.sarif import to_sarif


def main(argv: list[str] | None = None, *, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog)
    p.add_argument("path", type=Path)
    p.add_argument("--break", dest="chaos", action="append", default=[], metavar="WORKER=N",
                   help=f"make a worker's first N attempts fail; workers: {', '.join(WORKERS)}")
    p.add_argument("--json", action="store_true")
    p.add_argument("--sarif", type=Path, metavar="FILE", help="also write the report as SARIF, for code scanning")
    args = p.parse_args(argv)
    chaos = {}
    for item in args.chaos:
        name, _, n = item.partition("=")
        if name not in WORKERS or not n.isdigit():
            p.error(f"bad --break value: {item}")
        chaos[name] = int(n)

    if not args.path.is_file():
        p.error(f"no such file: {args.path}")
    if args.sarif is not None and not args.sarif.parent.is_dir():
        p.error(f"no such directory: {args.sarif.parent}")
    if args.sarif is not None and args.sarif.is_dir():
        p.error(f"this is a directory: {args.sarif}")

    try:
        sarif_uri = args.path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        sarif_uri = args.path.name

    sys.stdout.reconfigure(encoding="utf-8")  # findings hold characters a Windows console code page lacks
    report = audit(args.path, chaos)
    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        kept = [f for f in report.findings if f.status not in ("rejected", "note")]
        notes = sum(f.status == "note" for f in report.findings)
        print(f"{report.target}: {len(kept)} findings, {notes} notes, {len(report.findings) - len(kept) - notes} rejected, "
              f"{report.seconds:.0f}s, {report.input_tokens}+{report.output_tokens} tokens, "
              f"{' then '.join(report.models)}\n")
        for f in kept:
            print(f"[{f.status.upper()}] {f.severity} {f.bug_class} in {f.contract}.{f.function} "
                  f"lines {f.lines}: {f.title}")
            print(f"    similar: {', '.join(f.references) or 'none'}")
        for f in report.findings:
            if f.status in ("note", "rejected"):
                title = " ".join(f.title.splitlines())
                reason = " ".join(f.explanation.rpartition("\nJudge: ")[2].splitlines())
                print(f"[{f.status.upper()}] {title}: {reason}")
        print("\nCoverage")
        for c in report.coverage:
            state = "checked, quote verified" if c.checked else "NOT PROVEN" if c.claimed else "NOT CHECKED"
            count = f"{len(c.functions)} functions" if c.functions else ""
            print(f"  {c.surface:<26}{state:<25}{count}  {c.reason}")
            if not c.checked and c.functions:
                print(f"      {', '.join(c.functions)}")
        if report.error:
            print(f"\nERROR: {report.error}")

    if args.sarif is not None:
        args.sarif.write_text(json.dumps(to_sarif(report, sarif_uri), indent=2, ensure_ascii=False), encoding="utf-8")

    return 1 if report.error else 0


if __name__ == "__main__" and main():
    sys.exit(1)
