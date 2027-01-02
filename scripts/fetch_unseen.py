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
from fetch_projects import CACHE, ROOT, SETTINGS, clone, complete, git, package_folder, unpack

from cassandra_audit.agents.graph import list_functions
from cassandra_audit.project import load

# Libraries that these projects name in their own way: npm package and version, or repository and commit.
LIBRARIES = {
    "2024-01-init-capital-invitational": {
        "contracts/.cache/OpenZeppelin/v4.9.3": ("@openzeppelin/contracts", "4.9.3"),
        "contracts/.cache/OpenZeppelin-Upgradeable/v4.9.3": ("@openzeppelin/contracts-upgradeable", "4.9.3")},
    "2024-04-noya": {"node_modules/@openzeppelin/contracts-5.0": ("@openzeppelin/contracts", "5.0.2")},
    "2024-03-abracadabra-money": {
        "lib/openzeppelin-contracts": ("https://github.com/OpenZeppelin/openzeppelin-contracts",
                                       "e50c24f5839db17f46991478384bfda14acfb830"),
        "lib/solmate": ("https://github.com/transmissions11/solmate", "0384dbaaa4fcb5715738a9254a7c0a4cb62cf458"),
        "lib/solady": ("https://github.com/Vectorized/solady", "9deb9ed36a27261a8745db5b7cd7f4cdc3b1cd4e"),
        "lib/BoringSolidity": ("https://github.com/Abracadabra-money/BoringSolidity",
                               "16e10d3faa1a5eda32668619b6c560e925d85255")}}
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
    for target, (source, version) in LIBRARIES.get(audit["id"], {}).items():
        if (repo / target).exists():
            continue
        if source.startswith("https:"):
            (repo / target).mkdir(parents=True)
            git(repo / target, "init", "-q")
            git(repo / target, "fetch", "-q", "--depth", "1", source, version)
            git(repo / target, "-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD")
        else:
            unpack(repo, source, version, target)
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
