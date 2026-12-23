"""Turn reports into numbers. See README.md for what each one means."""

import math

from cassandra_audit.evals.benchmark import Case, Gold, functions
from cassandra_audit.schema import Finding, Report


def wilson(hits: int, n: int, z: float = 1.96) -> list[float]:
    if not n:
        return [0.0, 1.0]
    p, d = hits / n, 1 + z * z / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(max(0, mid - half) / d, 3), round(min(d, mid + half) / d, 3)]


def ratio(hits: int, n: int) -> float | None:
    return round(hits / n, 3) if n else None


def located(finding: Finding, gold: Gold, spans: list[tuple[str, str, int, int]]) -> bool:
    if any(abs(a - b) <= 3 for a in finding.lines for b in gold.lines):
        return True
    name = finding.function.split("(")[0].split(".")[-1]
    name = "constructor" if name and name == finding.contract else name or "fallback"
    return any((contract, function) == (finding.contract, name)
               or any(first <= n <= last for n in finding.lines)
               for contract, function, first, last in spans
               if any(first <= n <= last for n in gold.lines))


def active(report: Report) -> list[Finding]:
    """What the report calls a bug. A crashed audit delivered nothing, whatever it had found before."""
    return [] if report.error else [f for f in report.findings if f.status not in ("rejected", "note")]


def matches(case: Case, finding: Finding, spans: list) -> bool:
    return any(g.bug_class == finding.bug_class and located(finding, g, spans) for g in case.gold)


def unlabelled(cases: list[Case], reports: dict[str, Report]) -> list[tuple[Case, Finding]]:
    """Findings on buggy files that match no label: maybe wrong, maybe just not labelled."""
    out = []
    for case in cases:
        spans = functions(case.path.read_text(encoding="utf-8"))
        out += [(case, f) for f in active(reports[case.id]) if case.gold and not matches(case, f, spans)]
    return out


def score(cases: list[Case], reports: dict[str, Report]) -> dict:
    reports = {c.id: reports.get(c.id) or Report(target=str(c.path), error="no report") for c in cases}
    per_class: dict[str, dict] = {}
    for case in cases:
        spans, found = functions(case.path.read_text(encoding="utf-8")), active(reports[case.id])
        for bug in dict.fromkeys(g.bug_class for g in case.gold):
            same = [f for f in found if f.bug_class == bug]
            row = per_class.setdefault(bug, {"n": 0, "class": 0, "located": 0})
            row["n"] += 1
            row["class"] += bool(same)
            row["located"] += any(located(f, g, spans) for f in same for g in case.gold
                                  if g.bug_class == bug)
    n, by_class, by_line = (sum(r[k] for r in per_class.values()) for k in ("n", "class", "located"))

    buggy, clean = [c for c in cases if c.gold], [c for c in cases if not c.gold]
    clean_run = [c for c in clean if not reports[c.id].error]
    flagged = sum(bool(active(reports[c.id])) for c in clean_run)
    extras = len(unlabelled(buggy, reports))
    matched = sum(len(active(reports[c.id])) for c in buggy) - extras
    on_clean = sum(len(active(reports[c.id])) for c in clean_run)
    total = matched + extras + on_clean
    seconds = sorted(reports[c.id].seconds for c in cases)
    return {
        "cases": len(cases), "buggy": len(buggy), "clean": len(clean),
        "recall_class": ratio(by_class, n), "recall_class_ci95": wilson(by_class, n),
        "recall_located": ratio(by_line, n), "recall_located_ci95": wilson(by_line, n),
        "per_class": {k: {**r, "recall_class": ratio(r["class"], r["n"]),
                          "recall_located": ratio(r["located"], r["n"])}
                      for k, r in sorted(per_class.items())},
        # A crashed control was not audited, so it is an error and not a true negative.
        "clean_audited": len(clean_run), "clean_flagged": flagged,
        "false_positive_rate": ratio(flagged, len(clean_run)),
        "false_positive_rate_ci95": wilson(flagged, len(clean_run)),
        "findings": total, "findings_matching_label": matched, "findings_unlabelled": extras,
        "findings_on_clean": on_clean,
        # Low end: every unlabelled finding is wrong. High end: every one is a real bug.
        "precision_range": [ratio(matched, total), ratio(matched + extras, total)],
        # A crash covered nothing.
        "uncovered_share": ratio(sum(bool(r.error) or any(not c.checked for c in r.coverage)
                                     for r in reports.values()), len(cases)),
        "errors": sum(bool(reports[c.id].error) for c in cases),
        "input_tokens": sum(reports[c.id].input_tokens for c in cases),
        "output_tokens": sum(reports[c.id].output_tokens for c in cases),
        "seconds_mean": round(sum(seconds) / len(seconds), 2) if seconds else None,
        "seconds_p95": round(seconds[math.ceil(0.95 * len(seconds)) - 1], 2) if seconds else None,
    }
