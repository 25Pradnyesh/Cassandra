"""Download SmartBugs Curated at a pinned commit and rebuild data/benchmark/manifest.json."""

import json
import subprocess
from collections import defaultdict

from cassandra_audit.evals.benchmark import DATA, RAW, case_id, sanitize

URL = "https://github.com/smartbugs/smartbugs-curated"
COMMIT = "230e649123477eff332742a59a1c7cc6dc286cab"
# short_addresses has a single case, so it can only be in one split.
DEV = {"unchecked_low_level_calls": 4, "reentrancy": 3, "access_control": 2, "arithmetic": 2,
       "bad_randomness": 1, "denial_of_service": 1, "time_manipulation": 1, "front_running": 1,
       "other": 1, "clean": 4}


def git(*args: str) -> None:
    subprocess.run(["git", "-C", str(RAW), *args], check=True)


if not (RAW / "vulnerabilities.json").exists():
    RAW.mkdir(parents=True, exist_ok=True)
    git("init", "-q")
    git("config", "core.autocrlf", "false")
    git("fetch", "-q", "--depth", "1", URL, COMMIT)
    git("checkout", "-q", "FETCH_HEAD")

# Two pairs are the same code once annotations and names are gone; each becomes one case.
by_code: dict[str, dict] = {}
code_lines: dict[str, list[int]] = {}
for item in json.loads((RAW / "vulnerabilities.json").read_text(encoding="utf-8")):
    code = sanitize((RAW / item["path"]).read_text(encoding="utf-8"))
    # Labels point at lines of the annotated file; sanitizing keeps those numbers.
    gold = [{"bug_class": v["category"], "lines": v["lines"]} for v in item["vulnerabilities"]]
    filled = [n for n, line in enumerate(code.split("\n"), 1) if line.strip()]
    key = "\n".join("".join(line.split()) for line in code.split("\n") if line.strip())
    if key in by_code:
        # The annotations sat on different lines, so translate to the kept file's numbering.
        kept = dict(zip(filled, code_lines[key], strict=True))
        gold = [{**g, "lines": [kept[n] for n in g["lines"]]} for g in gold]
        by_code[key]["gold"] += [g for g in gold if g not in by_code[key]["gold"]]
    else:
        by_code[key] = {"id": case_id(item["path"]), "source": item["path"], "gold": gold}
        code_lines[key] = filled
cases = list(by_code.values())
cases += [{"id": case_id(f.name), "source": f"clean/{f.name}", "gold": []}
          for f in (DATA / "clean").glob("*.sol")]

groups = defaultdict(list)
for case in sorted(cases, key=lambda c: c["id"]):  # hash order: fixed, unrelated to content
    groups[case["gold"][0]["bug_class"] if case["gold"] else "clean"].append(case)
for name, group in groups.items():
    for i, case in enumerate(group):
        case["split"] = "dev" if i < DEV.get(name, 0) else "test"

manifest = {"url": URL, "commit": COMMIT, "cases": sorted(cases, key=lambda c: c["id"])}
(DATA / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8",
                                    newline="\n")
print({s: sum(c["split"] == s for c in cases) for s in ("dev", "test")})
