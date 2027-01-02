"""Build data/cache/real/projects: each file of the real-contract test inside its own project, buggy and fixed.

Run scripts/fetch_real.py first. A project here is the audited file, every file it imports and the import
settings, nothing else. No code of these projects is installed, built or run: library folders come from git,
npm packages are only unpacked, and only their Solidity files are kept.

uv run python scripts/fetch_projects.py
"""

import io
import json
import re
import shutil
import subprocess
import tarfile
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cassandra_audit.project import Project, load

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/cache/real"
SETTINGS = ("foundry.toml", "remappings.txt")


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "core.longpaths=true", *args], check=True)


def clone(audit: str, ref: str, file: str) -> Path:
    repo = CACHE / "repos" / audit
    if not (repo / ".done").exists():
        repo.mkdir(parents=True, exist_ok=True)
        git(repo, "init", "-q")
        git(repo, "fetch", "-q", "--depth", "1", f"https://github.com/evmbench-org/{audit}", ref)
        git(repo, "-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD")
        modules = repo / ".gitmodules"
        paths = re.findall(r"path = (\S+)", modules.read_text("utf-8")) if modules.exists() else []
        inside = package_folder(repo, repo / file).relative_to(repo)  # sibling packages are not needed
        if paths := [p for p in paths if Path(p).is_relative_to(inside)]:
            git(repo, "submodule", "update", "-q", "--init", "--recursive", "--depth", "1", "--", *paths)
        (repo / ".done").touch()
    return repo


def package_folder(repo: Path, file: Path) -> Path:
    """The folder of the package the file belongs to: the nearest one with package.json or foundry.toml."""
    return next(p for p in file.parents if p == repo or any((p / n).exists() for n in ("package.json", "foundry.toml")))


def wanted_version(folder: Path, name: str) -> str:
    """The version the project locked, else the range it asks for, else the latest."""
    try:
        lock = json.loads((folder / "package-lock.json").read_text("utf-8"))
        if entry := lock.get("packages", {}).get(f"node_modules/{name}") or lock.get("dependencies", {}).get(name):
            return entry["version"]
    except OSError:
        pass
    for lock in ("yarn.lock", "pnpm-lock.yaml"):
        try:
            text = (folder / lock).read_text("utf-8")
        except OSError:
            continue
        patterns = (rf'^"?{re.escape(name)}@[^\n]*:\n\s+version "?([\w.-]+)', rf"^\s+'?/?{re.escape(name)}[@/](\d[\w.-]*)")
        if found := next((m for p in patterns if (m := re.search(p, text, re.M))), None):
            return found[1]
    try:
        package = json.loads((folder / "package.json").read_text("utf-8"))
        return (package.get("dependencies", {}) | package.get("devDependencies", {})).get(name, "latest")
    except OSError:
        return "latest"


def unpack(folder: Path, name: str, version: str = "", target: str = "") -> str:
    """Put the Solidity files of one npm package in node_modules. Its scripts never run."""
    version = version or wanted_version(folder, name)
    npm = shutil.which("npm")
    out = subprocess.run([npm, "view", f"{name}@{version}", "version", "dist.tarball", "--json"],
                         capture_output=True, text=True, cwd=CACHE)
    data = json.loads(out.stdout or "{}")
    data = data[-1] if isinstance(data, list) else data
    url = data.get("dist.tarball", "")
    if urllib.parse.urlsplit(url).hostname != "registry.npmjs.org":
        return f"{name}@{version}: not on npm"
    with urllib.request.urlopen(url, timeout=120) as reply:
        archive = tarfile.open(fileobj=io.BytesIO(reply.read()))
    target = (folder / (target or f"node_modules/{name}")).resolve()
    for member in archive:
        path = (target / Path(*Path(member.name).parts[1:])).resolve()
        if member.isfile() and path.suffix == ".sol" and path.is_relative_to(target):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.extractfile(member).read())
    return f"{name}@{data['version']}"


def complete(file: Path, folder: Path) -> tuple[Project, list[str]]:
    """Load a file, fetching the npm packages its imports need until nothing new turns up."""
    tried: dict[str, str] = {}
    while True:
        project = load(file, folder)
        names = {"/".join(value.split("/")[:2 if value[0] == "@" else 1])
                 for value in project.missing if re.match(r"@?[a-z]", value) and "/" in value}
        new = {n for n in names if n not in tried and not (folder / "node_modules" / n).exists()}
        if not new:
            return project, list(tried.values())
        for name in sorted(new):
            tried[name] = unpack(folder, name)


def build(audit: str, cases: list[dict]) -> list[str]:
    repo, lines = clone(audit, cases[0]["ref"], cases[0]["file"]).resolve(), []
    for case in cases:
        file = repo / case["file"]
        folder = package_folder(repo, file)
        original = file.read_bytes()
        try:
            for version in ("buggy", "fixed"):
                audited = next((CACHE / "cases" / case["id"] / version).glob("*.sol")).read_bytes()
                file.write_bytes(audited)
                project, packages = complete(file, folder)
                out = CACHE / "projects" / case["id"] / version
                shutil.rmtree(out, ignore_errors=True)
                settings = [p / n for f in project.files for p in f.parents if p.is_relative_to(folder)
                            for n in SETTINGS if (p / n).exists()]
                for source in dict.fromkeys([*project.files, *settings]):
                    copy = out / source.relative_to(folder)
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    copy.write_bytes(source.read_bytes())
                again = load(out / file.relative_to(folder), out)
                assert len(again.files) == len(project.files) and again.missing == project.missing, case["id"]
                lines.append(f"{case['id']}/{version}: {len(project.files) - 1} imports, missing "
                             f"{project.missing or 'none'} {' '.join(packages)}")
        finally:
            file.write_bytes(original)
    return lines


if __name__ == "__main__":
    audits: dict[str, list[dict]] = {}
    for case in json.loads((ROOT / "data/real/manifest.json").read_text("utf-8"))["cases"]:
        audits.setdefault(case["audit"], []).append(case)
    with ThreadPoolExecutor(6) as pool:
        for lines in pool.map(lambda item: build(*item), audits.items()):
            print("\n".join(lines), flush=True)
