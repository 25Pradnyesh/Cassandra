"""Prepare the local checkout and check what is ready."""

import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cassandra_audit import doctor

REPO = doctor.REPO
SOLC = "0.8.28"


def _compiler() -> None:
    from cassandra_audit.mcp_server import tools

    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        scratch = Path(tmp)
        if tools._compiler([SOLC], scratch) is not None:
            print(f"Solidity {SOLC} is already installed.", flush=True)
            return
        print(f"Downloading the release list and Solidity {SOLC} from the official Solidity site.", flush=True)
        if tools._download_compiler([SOLC], scratch) is None:
            raise RuntimeError(f"could not install Solidity {SOLC}")


def _search() -> None:
    if doctor._past_bugs()[0]:
        print("The search index is already built.", flush=True)
        return
    print("Downloading SWC entries and audit PDFs from GitHub and the embedding model from Hugging Face.", flush=True)
    subprocess.run([sys.executable, "-I", str(REPO / "scripts" / "fetch_rag.py")], cwd=REPO, check=True)


def _page() -> None:
    if os.getenv("CASSANDRA_NO_PAGE"):  # the GitHub Action shows no page
        print("The web page is switched off.", flush=True)
        return
    web = REPO / "web"
    built = web / "dist" / "index.html"
    sources = [web / "index.html", web / "package-lock.json", web / "vite.config.ts", web / "tsconfig.json",
               web / "package.json", *(web / "src").rglob("*"), *(web / "public").rglob("*")]
    if built.is_file() and all(f.stat().st_mtime <= built.stat().st_mtime for f in sources if f.is_file()):
        print("The web page is already built.", flush=True)
        return
    node = doctor._on_path("node.exe" if os.name == "nt" else "node")
    if node is None:
        print("Optional web page skipped. Install Node 22.12 or newer to build it. The audit engine still works.", flush=True)
        return
    version = subprocess.run([node, "--version"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", version)
    if match is None or tuple(map(int, match.groups())) < (22, 12, 0):
        print(f"Optional web page skipped. Node 22.12 or newer is needed (found {version}). "
              "The audit engine still works.", flush=True)
        return
    npm = doctor._on_path("npm.cmd" if os.name == "nt" else "npm")
    if npm is None:
        raise RuntimeError("npm is missing")
    print("Downloading the locked web dependencies with npm ci.", flush=True)
    subprocess.run([npm, "ci"], cwd=web, check=True)
    print("Building the local web page with npm run build.", flush=True)
    subprocess.run([npm, "run", "build"], cwd=web, check=True)


def main() -> int:
    failed = False
    for name, step, fallback in (
        ("Solidity compiler", _compiler, "The claims checker and any previously built web page still work."),
        ("search index", _search, "Audits can still run without similar past findings."),
        ("web page", _page, "The audit CLI and local API still work."),
    ):
        print(f"Checking the {name}.", flush=True)
        try:
            step()
        except Exception as exc:
            failed = True
            print(f"Failed to prepare the {name}: {exc}. {fallback}", flush=True)
    print("Running the doctor to check which tools are ready.", flush=True)
    status = doctor.main()
    return 1 if failed else status
