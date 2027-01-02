"""Check the setup without calling a model: uv run python -m cassandra_audit.doctor"""

import importlib.util
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from cassandra_audit._chat_api import api_base, api_host
from cassandra_audit.llm import cli, models

REPO = Path(__file__).resolve().parents[2]


SIGN_IN = {"codex": (["login", "status"], "codex login"), "claude": (["auth", "status"], "claude auth login")}


def _model() -> tuple[bool, str]:
    """Check CLI sign-in or report the API configuration without contacting it."""
    if base := api_base():
        try:
            host = api_host(base)
        except ValueError as error:
            return False, str(error)
        key_status = "key not checked" if os.getenv("CASSANDRA_API_KEY") else "no key is set"
        return True, "; ".join(f"{model} through {host} ({key_status})" for model in models())
    results = [_one_model(m) for m in models()]
    return all(ok for ok, _ in results), "; ".join(text for ok, text in results if ok == all(r[0] for r in results))


def _one_model(model: str) -> tuple[bool, str]:
    name = cli(model)
    exe = _on_path(name)
    if not exe:
        return False, f"{model} needs the {name} CLI: install it and sign in"
    if name not in SIGN_IN:
        return True, f"{model} through {name} (sign-in not checked)"
    args, fix = SIGN_IN[name]
    try:
        signed_in = subprocess.run([exe, *args], cwd=REPO, capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        signed_in = False
    return signed_in, f"{model} through {name}" if signed_in else f"run `{fix}`"


def _on_path(name: str) -> str | None:
    # Windows can search the caller's folder before PATH.
    for folder in map(Path, os.get_exec_path()):
        if folder.is_absolute() and (exe := shutil.which(str(folder / name))):
            return exe
    return None


def _compiler() -> tuple[bool, str]:
    from cassandra_audit.mcp_server import tools
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        found = tools._compiler(["^0.8.0"], Path(tmp)) is not None
    return found, "Solidity 0.8 compiler" if found else "run `uv run solc-select install 0.8.28`"


def _slither() -> tuple[bool, str]:
    from cassandra_audit.mcp_server import tools
    found = tools._executable("slither", REPO) is not None
    return found, "Slither" if found else "run `uv sync`"


def _past_bugs() -> tuple[bool, str]:
    from cassandra_audit.rag.corpus import CACHE
    from cassandra_audit.rag.retrieval import index_path, read_chunks
    index = index_path(CACHE)
    found = all((index / name).is_file() for name in (
        "qdrant/meta.json", "qdrant/collection/chunks/storage.sqlite")) and bool(read_chunks(index))
    return found, "library of past bugs" if found else "run `uv run cassandra setup`"


def problems() -> int:
    missing = [m for m in ("langgraph", "mcp", "solc_select", "sentence_transformers", "starlette", "uvicorn")
               if importlib.util.find_spec(m) is None]
    if missing:
        print(f"MISSING  Python packages ({', '.join(missing)}): run `uv sync`")
        return 1
    count = 0
    for check in (_model, _compiler, _slither, _past_bugs):
        ok, text = check()
        count += not ok
        print(f"{'ok     ' if ok else 'MISSING'}  {text}")
    page = (REPO / "web/dist/index.html").is_file()
    print(f"{'ok     ' if page else 'optional'}  web page{'' if page else ': run `uv run cassandra setup` with Node installed'}")
    return count


def main() -> int:
    return 1 if problems() else 0


if __name__ == "__main__":
    raise SystemExit(main())
