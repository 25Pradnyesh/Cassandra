"""Review interactions between the project's audited Solidity files."""

import json
import re
import time
from collections import Counter
from itertools import combinations
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from cassandra_audit.agents.graph import UNTRUSTED
from cassandra_audit.llm import complete, fence_untrusted
from cassandra_audit.project import _Resolver, directives
from cassandra_audit.schema import BugClass, Coverage, Evidence, Finding, Report, Severity
from cassandra_audit.solidity import _NON_CODE, _mask, numbered, split_source_lines, strip_comments

SURFACE = "contracts together"
SOURCE_LIMIT = 150_000
_WORD = r"[A-Za-z_$][\w$]*"
_DECLARATION = re.compile(rf"(?<![\w$])(?:contract|interface|library)\s+({_WORD})")


class _Output(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Place(_Output):
    file: str
    function: str
    line: int
    quote: str


class Pair(_Output):
    first: Place
    second: Place


class CrossFinding(_Output):
    severity: Severity
    title: str
    explanation: str
    confidence: float = Field(ge=0, le=1)
    bug_class: BugClass
    places: list[Place] = Field(min_length=2)


class CrossResult(_Output):
    findings: list[CrossFinding]
    pairs: list[Pair]


def _connections(sources: dict[str, str], folder: Path) -> list[tuple[str, str]]:
    contracts, mentions, imports = {}, {}, {}
    resolver = _Resolver(folder.resolve())
    for name, source in sources.items():
        code = _NON_CODE.sub(_mask, source)
        contracts[name] = set(_DECLARATION.findall(code))
        mentions[name] = set(re.findall(_WORD, _DECLARATION.sub(" ", code)))
        imports[name] = {
            path.relative_to(resolver.root).as_posix()
            for kind, value in directives(source)
            if kind == "import" and (path := resolver.find(resolver.root / name, value)) is not None
        }
    return [(a, b) for a, b in combinations(sources, 2)
            if a in imports[b] or b in imports[a] or contracts[a] & mentions[b] or contracts[b] & mentions[a]]


def _select(sources: dict[str, str], pairs: list[tuple[str, str]]) -> dict[str, str]:
    degree = Counter(name for pair in pairs for name in pair)
    listings = {name: numbered(sources[name]) for name in degree}
    selected = {}
    remaining = SOURCE_LIMIT
    for pair in sorted(pairs, key=lambda pair: -sum(degree[name] for name in pair)):
        added = {name: listings[name] for name in pair if name not in selected}
        size = sum(len(listing) for listing in added.values())
        if size <= remaining:
            selected.update(added)
            remaining -= size
    return selected


def _squash(line: str) -> str:
    return "".join(strip_comments(line).split())


def _quote_lines(source: str) -> dict[int, str]:
    return {n: _squash(line) for n, (line, code) in
            enumerate(zip(split_source_lines(source), split_source_lines(strip_comments(source))), 1)
            if any(c.isalnum() or c == "_" for c in code)}


def _matches(place: Place, lines: dict[str, dict[int, str]]) -> bool:
    return _squash(place.quote) == lines.get(place.file, {}).get(place.line)


def _finding(item: CrossFinding) -> Finding:
    first, *others = item.places
    related = "\n".join(f"Related code in {p.file}, {p.function}, line {p.line}: {p.quote}" for p in others)
    return Finding(contract=first.file, function=first.function, lines=[first.line],
                   severity=item.severity, title=item.title, explanation=f"{item.explanation}\n\n{related}",
                   confidence=item.confidence, bug_class=item.bug_class, status="unreviewed", source="cross")


def _review(files: list[Path], folder: Path, report: Report) -> None:
    sources = {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8-sig", errors="replace")
               for path in sorted(files, key=Path.as_posix)}
    pairs = _connections(sources, folder)
    selected = _select(sources, pairs)
    connected = {name for pair in pairs for name in pair}
    for names, reason in ((sources.keys() - connected, "No link to another file"),
                          (connected - selected.keys(), "Left out under the source limit")):
        if names:
            report.coverage.append(Coverage(surface=SURFACE, checked=False,
                                            reason=f"{reason}: {', '.join(sorted(names))}"))
    if not selected:
        return

    prompt = (
        "Review the supplied Solidity files together. Report only bugs that require code from at least "
        "two different files. Explain the steps and harm in plain language. No findings is a valid answer. "
        "For each finding give places in at least two files. In pairs, list each pair you examined, with "
        "one place from each file showing where they meet. Use the exact relative file names, "
        "and give a numbered line and a quote of the complete source line without its number.\n"
        f"Pairs to examine: {json.dumps([p for p in pairs if selected.keys() >= set(p)], ensure_ascii=False)}\n"
        + UNTRUSTED + "\n".join(f"File {json.dumps(name, ensure_ascii=False)}:\n{fence_untrusted('source', code)}"
                                for name, code in selected.items()))
    try:
        result, usage = complete(prompt, CrossResult)
    except Exception:
        result, usage = complete(prompt, CrossResult)
    report.input_tokens, report.output_tokens = usage.input_tokens, usage.output_tokens
    report.models = [usage.model] if usage.model else []

    lines = {name: _quote_lines(sources[name]) for name in selected}
    for item in result.findings:
        if len({p.file for p in item.places}) >= 2 and all(_matches(p, lines) for p in item.places):
            report.findings.append(_finding(item))
    rejected = len(result.findings) - len(report.findings)
    if rejected:
        report.coverage.append(Coverage(surface=SURFACE, checked=False, claimed=True,
                                        reason=f"Findings without valid quotes across files: {rejected}"))

    candidates = set(pairs)
    proven, claimed = {}, set()
    for pair in result.pairs:
        places = (pair.first, pair.second)
        key = tuple(sorted(p.file for p in places))
        if key in candidates:
            claimed.add(key)
            if all(_matches(p, lines) for p in places):
                proven[key] = [Evidence(function=p.function, line=p.line, quote=p.quote, why=p.file) for p in places]
    for keys, checked, was_claimed, reason in (
        (proven.keys(), True, False, "Pairs checked"),
        (claimed - proven.keys(), False, True, "Pairs with unverified quotes"),
        (candidates - claimed, False, False, "Pairs not checked"),
    ):
        if keys:
            names = ", ".join(f"{a} and {b}" for a, b in sorted(keys))
            report.coverage.append(Coverage(surface=SURFACE, checked=checked, claimed=was_claimed,
                                            reason=f"{reason}: {names}",
                                            evidence=[hit for key in sorted(keys) for hit in proven.get(key, [])]))


def review(files: list[Path], folder: Path) -> Report:
    report = Report(target=str(folder))
    if len(files) < 2:
        return report
    start = time.perf_counter()
    try:
        _review(files, folder, report)
    except Exception as exc:
        report.error = f"{type(exc).__name__}: {exc}"
        report.coverage.append(Coverage(surface=SURFACE, checked=False, reason="Contracts were not checked together"))
    report.seconds = time.perf_counter() - start
    return report
