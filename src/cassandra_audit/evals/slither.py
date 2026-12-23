"""Slither as a baseline auditor."""

import json
import re
import subprocess
import sys
import tempfile
import threading
from functools import cache
from pathlib import Path

from solc_select import solc_select

from cassandra_audit.schema import BugClass, Coverage, Finding, Report

B = BugClass
# Fixed before the first benchmark run and not tuned on its results. Slither has no detector for
# integer overflow, transaction order or short addresses. Other High/Medium/Low detectors count
# as OTHER; Informational and Optimization ones are dropped.
DETECTORS: dict[str, BugClass] = {
    "reentrancy-balance": B.REENTRANCY,
    "reentrancy-benign": B.REENTRANCY,
    "reentrancy-eth": B.REENTRANCY,
    "reentrancy-events": B.REENTRANCY,
    "reentrancy-no-eth": B.REENTRANCY,
    "arbitrary-send-erc20": B.ACCESS_CONTROL,
    "arbitrary-send-erc20-permit": B.ACCESS_CONTROL,
    "arbitrary-send-eth": B.ACCESS_CONTROL,
    "controlled-array-length": B.ACCESS_CONTROL,
    "controlled-delegatecall": B.ACCESS_CONTROL,
    "protected-vars": B.ACCESS_CONTROL,
    "suicidal": B.ACCESS_CONTROL,
    "tx-origin": B.ACCESS_CONTROL,
    "unprotected-upgrade": B.ACCESS_CONTROL,
    "unchecked-lowlevel": B.UNCHECKED_CALLS,
    "unchecked-send": B.UNCHECKED_CALLS,
    "unchecked-transfer": B.UNCHECKED_CALLS,
    "unused-return": B.UNCHECKED_CALLS,
    "calls-loop": B.DENIAL_OF_SERVICE,
    "return-bomb": B.DENIAL_OF_SERVICE,
    "gelato-unprotected-randomness": B.BAD_RANDOMNESS,
    "weak-prng": B.BAD_RANDOMNESS,
    "timestamp": B.TIME_MANIPULATION,
    "chainlink-feed-registry": B.PRICE_ORACLE,
    "chronicle-unchecked-price": B.PRICE_ORACLE,
    "pyth-deprecated-functions": B.PRICE_ORACLE,
    "pyth-unchecked-confidence": B.PRICE_ORACLE,
    "pyth-unchecked-publishtime": B.PRICE_ORACLE,
}
CONFIDENCE = {"High": 0.9, "Medium": 0.6, "Low": 0.3}
_install = threading.Lock()


def _allows(pragma: str, version: tuple[int, ...]) -> bool:
    def one(op: str, *parts: str) -> bool:
        want = tuple(int(p or 0) for p in parts)
        return {"^": want <= version < (want[0], want[1] + 1), "~": want <= version < (want[0], want[1] + 1),
                ">=": version >= want, "<=": version <= want, ">": version > want,
                "<": version < want}.get(op, version == want)

    return any(all(one(*c) for c in re.findall(r"([\^~]|[<>]=?|=)?\s*v?(\d+)\.(\d+)(?:\.(\d+))?", part))
               for part in pragma.split("||"))


@cache
def _available() -> list[tuple[int, ...]]:
    return sorted(tuple(map(int, v.split("."))) for v in solc_select.get_available_versions())


def solc_for(source: str) -> Path:
    """Newest compiler every pragma allows, run by path so the global solc version is untouched."""
    pragmas = re.findall(r"pragma\s+solidity\s+([^;]+);", source)
    with _install:
        fits = [v for v in _available() if all(_allows(p, v) for p in pragmas)]
        if not fits:
            raise ValueError(f"no solc for pragma {pragmas}")
        version = ".".join(map(str, fits[-1]))
        if version not in solc_select.installed_versions():
            solc_select.install_artifacts([version], silent=True)
    return solc_select.artifact_path(version)


def _finding(result: dict) -> Finding:
    elements = result["elements"]
    node = next((e for e in elements if e["type"] in ("function", "node")), None)
    names = {"function": "", "contract": ""}
    while node:
        if node["type"] in names:
            names[node["type"]] = node["name"]
        node = node.get("type_specific_fields", {}).get("parent")
    exact = [e for e in elements if e["type"] == "node"] or [
        e for e in elements if e["type"] == "function"]
    # A contract or variable element spans too much to count as pointing at a line.
    lines = ({n for e in exact for n in e["source_mapping"]["lines"]}
             or {n for e in elements[:1] for n in e["source_mapping"]["lines"][:1]})
    return Finding(contract=names["contract"], function=names["function"], lines=sorted(lines),
                   bug_class=DETECTORS.get(result["check"], B.OTHER),
                   severity=result["impact"].lower(), title=result["check"],
                   explanation=re.sub(r"\([^()]*(?=\.sol#)", "(contract", result["description"]),
                   source="slither",
                   confidence=CONFIDENCE[result["confidence"]])


def audit(path: Path) -> Report:
    solc = solc_for(path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # no slither.config.json
        # shortcut: a timeout kills Slither but not a hung solc child, kill the tree if that occurs
        proc = subprocess.run([sys.executable, "-m", "slither", str(path.resolve()), "--json", "-",
                               "--solc", str(solc)], cwd=tmp, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180)
    try:
        output = json.loads(proc.stdout)
    except json.JSONDecodeError:
        output = {"success": False, "error": proc.stderr or f"no output, exit {proc.returncode}"}
    if not output["success"]:
        raise RuntimeError(f"slither failed: {str(output['error'])[-600:]}")
    found = [_finding(r) for r in output["results"].get("detectors", [])
             if r["impact"] in ("High", "Medium", "Low")]
    covered = set(DETECTORS.values())
    return Report(target=str(path), findings=found, coverage=[
        Coverage(surface=c, checked=c in covered, reason="" if c in covered else "no Slither detector")
        for c in BugClass if c != B.OTHER])
