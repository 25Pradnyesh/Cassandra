"""Check the setup without calling a model: uv run python -m cassandra_audit.doctor"""

import importlib.util
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _model() -> tuple[bool, str]:
    model = os.getenv("CASSANDRA_MODEL", "gpt-6.2-sol")
    name = "agy" if model.startswith("gemini") else "codex"
    exe = shutil.which(name)
    if not exe:
        return False, f"{model} needs the {name} CLI: install it and sign in"
    if name == "agy":
        return True, f"{model} through agy (sign-in not checked)"
    try:
        signed_in = subprocess.run([exe, "login", "status"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        signed_in = False
    return signed_in, f"{model} through codex" if signed_in else "run `codex login`"


def _compiler() -> tuple[bool, str]:
    from cassandra_audit.mcp_server import tools
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        found = tools._compiler(["^0.8.0"], Path(tmp)) is not None
    return found, "Solidity 0.8 compiler" if found else "run `uv run solc-select install 0.8.28`"


def _slither() -> tuple[bool, str]:
    from cassandra_audit.mcp_server import tools
    found = tools._executable("slither", REPO) is not None
    return found, "Slither" if found else "run `uv sync --all-extras`"


def _past_bugs() -> tuple[bool, str]:
    from cassandra_audit.rag.corpus import CACHE
    found = any((CACHE / "corpus" / "swc").glob("SWC-*.md"))
    return found, "library of past bugs" if found else "run `uv run python scripts/fetch_rag.py`"


def problems() -> int:
    missing = [m for m in ("langgraph", "mcp", "solc_select", "sentence_transformers", "starlette")
               if importlib.util.find_spec(m) is None]
    if missing:
        print(f"MISSING  Python packages ({', '.join(missing)}): run `uv sync --all-extras`")
        return 1
    count = 0
    for check in (_model, _compiler, _slither, _past_bugs):
        ok, text = check()
        count += not ok
        print(f"{'ok     ' if ok else 'MISSING'}  {text}")
    page = (REPO / "web/dist/index.html").is_file()
    print(f"{'ok     ' if page else 'optional'}  web page{'' if page else ': run `npm ci` and `npm run build` in web/'}")
    return count


if __name__ == "__main__":
    raise SystemExit(1 if problems() else 0)
