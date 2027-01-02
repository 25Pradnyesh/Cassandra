"""Build data/cache/real/projects for the EVMbench audits that fetch_real.py does not use.

These bugs have no official fix in the benchmark, so there is only a buggy version. Rule, fixed on 2027-01-02
before any run: every high-severity bug of an audit that no earlier test used, in the first Solidity file with a
function body that the auditors' text links to and the audited repository holds. Bugs without such a link are left out.

Run scripts/fetch_real.py first, then: uv run --with pyyaml python scripts/fetch_unseen.py
"""

import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from fetch_projects import CACHE, ROOT, SETTINGS, clone, complete, package_folder

from cassandra_audit.agents.graph import list_functions
from cassandra_audit.project import load

LINK = re.compile(r"github\.com/[^/\s]+/[^/\s]+/blob/[^/\s]+/([^\s)#\]]+\.sol)")


def locate(repo: Path, name: str) -> str | None:
    """The linked file, also when the benchmark moved the project into a subfolder."""
    if (repo / name).is_file():
        return name
    found = [p.relative_to(repo).as_posix() for p in repo.rglob(Path(name).name) if p.as_posix().endswith(f"/{name}")]
    return found[0] if len(found) == 1 else None


def attempt(config: Path) -> tuple[list[dict], list[str]]:
    for left in (2, 1, 0):
        try:
            return build(config)
        except (OSError, subprocess.CalledProcessError) as e:  # slow networks, and names Windows cannot store
            if not left:
                return [], [f"{config.parent.name}: left out, {str(e)[:200]}"]


def build(config: Path) -> tuple[list[dict], list[str]]:
    audit = yaml.safe_load(config.read_text("utf-8"))
    linked = {bug["id"]: LINK.findall((config.parent / "findings" / f"{bug['id']}.md").read_text("utf-8"))
              for bug in audit["vulnerabilities"]}
    if not any(linked.values()):
        return [], [f"{audit['id']}: no links"]
    ref = audit.get("base_commit") or "HEAD"
    repo = clone(audit["id"], ref, next(names[0] for names in linked.values() if names)).resolve()
    cases, log = {}, []
    for bug in audit["vulnerabilities"]:
        names = (path for n in linked[bug["id"]] if (path := locate(repo, n)))
        name = next((n for n in names if list_functions((repo / n).read_text("utf-8"))), None)
        if name is None:
            log.append(f"{audit['id']}/{bug['id']}: left out")
            continue
        case = cases.setdefault(name, {"audit": audit["id"], "file": name, "ref": ref, "bugs": [],
                                       "id": f"{audit['id']}/{Path(name).stem}",
                                       "lines": len((repo / name).read_text("utf-8").splitlines())})
        case["bugs"].append({"id": bug["id"], "title": bug["title"]})
    for case in cases.values():
        file = repo / case["file"]
        folder = package_folder(repo, file)
        project, _ = complete(file, folder)
        out = CACHE / "projects" / case["id"] / "buggy"
        shutil.rmtree(out, ignore_errors=True)
        settings = [p / n for f in project.files for p in f.parents if p.is_relative_to(folder)
                    for n in SETTINGS if (p / n).exists()]
        for source in dict.fromkeys([*project.files, *settings]):
            copy = out / source.relative_to(folder)
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(source.read_bytes())
        again = load(out / file.relative_to(folder), out)
        log.append(f"{case['id']}: {case['lines']} lines, {len(case['bugs'])} bugs, {len(again.files) - 1} imports, "
                   f"missing {again.missing or 'none'}")
    return list(cases.values()), log


if __name__ == "__main__":
    first = json.loads((ROOT / "data/real/manifest.json").read_text("utf-8"))
    used = {case["audit"] for case in first["cases"]}
    configs = [p for p in sorted((CACHE / "frontier-evals/project/evmbench/audits").glob("2*/config.yaml"))
               if p.parent.name not in used]
    found = []
    with ThreadPoolExecutor(6) as pool:
        for cases, log in pool.map(attempt, configs):
            found += cases
            print("\n".join(log), flush=True)
    manifest = {"source": first["source"], "commit": first["commit"], "cases": found}
    (ROOT / "data/real/unseen.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(len(found), "files,", sum(len(c["bugs"]) for c in found), "bugs")
