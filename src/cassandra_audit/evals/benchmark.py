"""SmartBugs Curated plus clean controls, with everything that gives the label away removed."""

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel

from cassandra_audit.schema import BugClass

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data/benchmark"
RAW = ROOT / "data/cache/smartbugs-curated"  # not vendored: its contracts have no clear license
NEUTRAL = ROOT / "data/cache/benchmark"

# Names the dataset authors chose to describe the bug. Names real deployers chose (random,
# Lottery, safeAdd) stay, except honeypots that announce themselves.
HINT = re.compile(
    r"(?i:reentran|modifierentrancy|overflow|underflow|sudicide|simplesuicide|phishable|insecure"
    r"|attack|vulnerab|unprotected|missing|_fixed|benign|callnotchecked|callchecked"
    r"|frontrunner|txorderdependence|predicttheblock|guesstherandom|randomnumbergenerator"
    r"|honey|homeyjar|drainme)|^Dos[A-Z]|DOS$")
STRING = r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''


class Gold(BaseModel):
    bug_class: BugClass
    lines: list[int]


class Case(BaseModel):
    id: str
    path: Path
    gold: list[Gold]  # empty for a clean control


def blank(text: str) -> str:
    return re.sub(r"[^\n]", " ", text)


def sanitize(source: str) -> str:
    """Drop all comments and rename telling identifiers. Line numbers do not move."""
    source = source.replace("\r\n", "\n")
    names: dict[str, str] = {}

    def neutral(m: re.Match) -> str:
        if m["comment"]:
            return blank(m[0])
        if m["name"] and HINT.search(m[0]):
            return names.setdefault(m[0], f"Item{len(names) + 1}")
        return m[0]

    return re.sub(rf"(?P<comment>//[^\n]*|/\*.*?\*/)|{STRING}|(?P<name>[A-Za-z_$][\w$]*)",
                  neutral, source, flags=re.S)


def functions(source: str) -> list[tuple[str, str, int, int]]:
    """(contract, function, first line, last line) of every body in comment-free source."""
    code = re.sub(STRING, lambda m: blank(m[0]), source)
    spans, contract = [], ""
    for m in re.finditer(
            r"\b(?:contract|library|interface)\s+(\w+)[^{;]*\{"
            r"|\b(?:(?:function|modifier)\b\s*(\w*)|(constructor|fallback|receive)\b)[^{;]*\{", code):
        if m[1]:
            contract = m[1]
            continue
        depth, end = 1, m.end()
        while depth and end < len(code):
            depth += {"{": 1, "}": -1}.get(code[end], 0)
            end += 1
        name = "constructor" if m[2] == contract else m[2] or m[3] or "fallback"
        spans.append((contract, name, code.count("\n", 0, m.start()) + 1,
                      code.count("\n", 0, end) + 1))
    return spans


def case_id(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:10]


def load_benchmark(split: str) -> list[Case]:
    if not (RAW / "vulnerabilities.json").exists():
        raise FileNotFoundError("benchmark missing; run: uv run python scripts/fetch_benchmark.py")
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    NEUTRAL.mkdir(parents=True, exist_ok=True)
    cases = []
    for entry in manifest["cases"]:
        if entry["split"] != split:
            continue
        source = (RAW if entry["gold"] else DATA) / entry["source"]
        # One folder and one name style for buggy and clean files, so the path says nothing.
        path = NEUTRAL / f"{entry['id']}.sol"
        path.write_text(sanitize(source.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        cases.append(Case(id=entry["id"], path=path, gold=entry["gold"]))
    return cases
