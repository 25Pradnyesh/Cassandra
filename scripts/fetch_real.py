"""Build data/cache/real: real audited contracts, each with its confirmed high-severity bugs and the official fix.

Source: EVMbench (openai/frontier-evals, project/evmbench). Rule, fixed before any run: every vulnerability
whose official patch changes exactly one Solidity file. Nothing is vendored: the audited code keeps its own
licences, so only paths, titles and results are committed.

uv run --with pyyaml python scripts/fetch_real.py
"""

import difflib
import json
import re
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

COMMIT = "b78dab1da774a6456b1ed9c48c9ff194ee3ff36d"
OUT = Path(__file__).resolve().parents[1] / "data/cache/real"
REPO = OUT / "frontier-evals"
# The fixed files carry a benchmark marker, and two list what was fixed. An auditor must not see either.
HINT = re.compile(r"evmbench:|\bPATCHED\b|\bH-\d+\b")


def git(*args: str) -> None:
    subprocess.run(["git", *args], check=True)


def without_hints(code: str) -> str:
    """Empty the comments that give the answer away. Line numbers do not move."""
    return "\n".join(re.sub(r"(//|^\s*\*).*", r"\1", line) if HINT.search(line) else line
                     for line in code.split("\n"))


if not REPO.exists():
    git("clone", "-q", "--filter=blob:none", "--sparse", "https://github.com/openai/frontier-evals", str(REPO))
git("-C", str(REPO), "sparse-checkout", "set", "project/evmbench")
git("-C", str(REPO), "checkout", "-q", COMMIT)

files: dict[tuple, dict] = {}
urls: dict[str, tuple] = {}
for config in sorted((REPO / "project/evmbench/audits").glob("2*/config.yaml")):
    audit = yaml.safe_load(config.read_text("utf-8"))
    for bug in audit["vulnerabilities"]:
        patches = [(k, v) for k, v in (bug.get("patch_path_mapping") or {}).items() if v.endswith(".sol")]
        if len(patches) != 1:
            continue
        patch, target = patches[0]
        ref = audit.get("base_commit") or "HEAD"
        case = files.setdefault((audit["id"], patch), {
            "audit": audit["id"], "file": target, "ref": ref, "bugs": []})
        folder = OUT / "cases" / audit["id"] / Path(patch).stem
        for name in ("buggy", "fixed"):
            (folder / name).mkdir(parents=True, exist_ok=True)
        buggy, fixed = (folder / name / Path(target).name for name in ("buggy", "fixed"))
        fixed.write_bytes(without_hints((config.parent / patch).read_text("utf-8")).encode())
        case["id"] = f"{audit['id']}/{Path(patch).stem}"
        case["bugs"].append({"id": bug["id"], "title": bug["title"]})
        urls[f"https://raw.githubusercontent.com/evmbench-org/{audit['id']}/{ref}/{target}"] = (buggy, fixed, case)


def fetch(item: tuple) -> None:
    url, (buggy, fixed, case) = item
    if not buggy.exists():
        with urllib.request.urlopen(url, timeout=60) as reply:
            buggy.write_bytes(reply.read())
    a, b = (f.read_text("utf-8").splitlines() for f in (buggy, fixed))
    assert not HINT.search("\n".join(a + b)), case["id"]
    changes = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    case["lines"] = len(a)
    case["patched_lines"] = [n + 1 for tag, i, j, _, _ in changes if tag != "equal"
                             for n in range(i, max(j, i + 1))]


with ThreadPoolExecutor(8) as pool:
    list(pool.map(fetch, urls.items()))

manifest = {"source": "openai/frontier-evals project/evmbench", "commit": COMMIT, "cases": list(files.values())}
path = OUT.parents[1] / "real" / "manifest.json"
path.parent.mkdir(exist_ok=True)
path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
print(len(files), "files,", sum(len(c["bugs"]) for c in files.values()), "bugs")
