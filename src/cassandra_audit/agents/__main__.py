"""uv run cassandra audit PATH [--yes] [--break worker=N]"""

import argparse
import json
import os
import sys
from pathlib import Path

from cassandra_audit.agents.cross import SURFACE, review
from cassandra_audit.agents.graph import WORKERS, audit
from cassandra_audit.llm import all_models_spent
from cassandra_audit.project import audit_files
from cassandra_audit.sarif import to_sarif
from cassandra_audit.schema import Coverage, Finding, Report
from cassandra_audit.solidity import STATE_AND_INHERITANCE


def main(argv: list[str] | None = None, *, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(prog=prog)
    p.add_argument("path", type=Path, help="Solidity file or project folder")
    p.add_argument("--yes", action="store_true", help="run the folder audit (about 35,000 input tokens per small file)")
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

    folder = args.path.is_dir()
    if not folder and not args.path.is_file():
        p.error(f"no such file: {args.path}")
    if args.sarif is not None and not args.sarif.parent.is_dir():
        p.error(f"no such directory: {args.sarif.parent}")
    if args.sarif is not None and args.sarif.is_dir():
        p.error(f"this is a directory: {args.sarif}")
    if args.sarif is not None and args.sarif.resolve().name.lower().endswith(".sol"):
        p.error(f"--sarif would overwrite a Solidity file: {args.sarif}")

    if folder:
        files, skipped = audit_files(args.path)
        if not files:  # a success would look like a clean project
            p.error(f"no contract with a function body in: {args.path}")
    else:
        files = [args.path]
    if args.sarif is not None and args.sarif.exists() and any(os.path.samefile(args.sarif, path) for path in files):
        p.error(f"--sarif would overwrite a contract being audited: {args.sarif}")

    sys.stdout.reconfigure(encoding="utf-8")  # findings hold characters a Windows console code page lacks
    if folder:
        return _audit_folder(args, chaos, files, skipped)

    sarif_uri = _sarif_uri(args.path, args.path.parent)
    report = audit(args.path, chaos)
    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        _print_report(report)

    if args.sarif is not None:
        args.sarif.write_text(json.dumps(to_sarif(report, sarif_uri), indent=2, ensure_ascii=False), encoding="utf-8")

    return 1 if report.error else 0


def _sarif_uri(path: Path, folder: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.relative_to(folder).as_posix()


def _kept(report: Report) -> list[Finding]:
    return [f for f in report.findings if f.status not in ("rejected", "note")]


def _print_report(report: Report) -> None:
    kept = _kept(report)
    notes = sum(f.status == "note" for f in report.findings)
    print(f"{report.target}: {len(kept)} findings, {notes} notes, {len(report.findings) - len(kept) - notes} rejected, "
          f"{report.seconds:.0f}s, {report.input_tokens}+{report.output_tokens} tokens, "
          f"{' then '.join(report.models)}\n")
    for f in kept:
        print(f"[{f.status.upper()}] {f.severity} {f.bug_class} in {f.contract}.{f.function} "
              f"lines {f.lines}: {f.title}")
        if f.source == "cross":
            print(f"    {f.explanation}")
        else:
            print(f"    similar: {', '.join(f.references) or 'none'}")
    for f in report.findings:
        if f.status in ("note", "rejected"):
            title = " ".join(f.title.splitlines())
            reason = " ".join(f.explanation.rpartition("\nJudge: ")[2].splitlines())
            print(f"[{f.status.upper()}] {title}: {reason}")
    print("\nCoverage")
    for c in report.coverage:
        state = "checked, quote verified" if c.checked else "NOT PROVEN" if c.claimed else "NOT CHECKED"
        functions = [f for f in c.functions if not f.endswith(f".{STATE_AND_INHERITANCE}")]
        count = f"{len(functions)} functions{' and state' if len(functions) < len(c.functions) else ''}" if c.functions else ""
        print(f"  {c.surface:<26}{state:<25}{count}  {c.reason}")
        if not c.checked and c.functions:
            print(f"      {', '.join(c.functions)}")
    if report.error:
        print(f"\nERROR: {report.error}")


def _audit_folder(args: argparse.Namespace, chaos: dict[str, int], files: list[Path], skipped: dict[str, int]) -> int:
    names = [path.relative_to(args.path).as_posix() for path in files]
    if not args.yes:
        print(f"{len(files)} contract files to audit, about {35_000 * len(files):,} input tokens:")
        for name in names:
            print(f"  {name}")
        for reason, count in sorted(skipped.items()):
            print(f"Left out: {count} {reason}")
        if len(files) >= 2:
            print("Contracts together: linked files are reviewed in batches, with a judge if findings are reported.")
        print("Nothing was audited yet. Add --yes to start.")
        return 0

    reports = []
    stopped = False
    limit_reached = False
    for i, (path, name) in enumerate(zip(files, names), 1):
        if stopped:
            report = Report(target=str(path), error="stopped before this file was audited")
        elif limit_reached:
            report = Report(target=str(path), error="usage limit reached before this file was audited")
        else:
            print(f"{i} of {len(files)}: {name}", file=sys.stderr)
            try:
                report = audit(path, chaos)
            except KeyboardInterrupt:
                stopped = True
                report = Report(target=str(path), error="stopped")
            except Exception as exc:
                report = Report(target=str(path), error=f"{type(exc).__name__}: {exc}")
        reports.append(report)
        if report.error and not limit_reached:
            print(f"{name}: {' '.join(report.error.splitlines())}", file=sys.stderr)
            if not stopped and all_models_spent():
                limit_reached = True
                print("All models have reached their usage limit. Run again later.", file=sys.stderr)
        if not args.json:
            _print_report(report)

    cross = None
    if limit_reached and len(files) >= 2:
        cross = Report(target=str(args.path), error="usage limit reached", coverage=[
            Coverage(surface=SURFACE, checked=False, reason="Contracts were not checked together"),
        ])
    elif not stopped and len(files) >= 2:
        try:
            cross = review(files, args.path)
        except KeyboardInterrupt:
            stopped = True
            cross = Report(target=str(args.path), error="stopped", coverage=[
                Coverage(surface=SURFACE, checked=False, reason="Contracts were not checked together"),
            ])
    if args.json:
        output = reports + ([cross] if cross is not None else [])
        print(json.dumps([report.model_dump(mode="json") for report in output], indent=2, ensure_ascii=False))
    else:
        if cross is not None:
            print("\nContracts together")
            _print_report(cross)
        print(f"\nSummary ({len(reports)} files)")
        for name, report in zip(names, reports):
            gaps = report.error or any(not c.checked for c in report.coverage)
            state = "FAILED, " if report.error else ""
            print(f"  {name}: {state}{len(_kept(report))} findings{', some parts not checked' if gaps else ''}")

    if args.sarif is not None:
        entries = []
        for path, name, report in zip(files, names, reports):
            if cross is not None:
                findings = report.findings + [f for f in cross.findings if f.contract == name]
                report = report.model_copy(update={"findings": findings})
            entries.append((report, _sarif_uri(path, args.path)))
        if cross is not None:
            entries.append((cross.model_copy(update={"findings": []}), _sarif_uri(args.path, args.path)))
        sarif = to_sarif(entries)
        args.sarif.write_text(json.dumps(sarif, indent=2, ensure_ascii=False), encoding="utf-8")
    if stopped:
        return 130
    return 1 if any(report.error for report in reports) or (cross is not None and cross.error) else 0


if __name__ == "__main__" and (status := main()):
    sys.exit(status)
