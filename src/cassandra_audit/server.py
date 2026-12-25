"""Local web app: uv run python -m cassandra_audit.server, then open http://127.0.0.1:8765"""

import json
import re
import tempfile
import threading
import time
from pathlib import Path
from uuid import uuid4

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from cassandra_audit.agents.graph import audit
from cassandra_audit.claims import check
from cassandra_audit.llm import cli, models
from cassandra_audit.solidity import function_spans

HOST, PORT = "127.0.0.1", 8765
SITE = Path(__file__).resolve().parents[2] / "web" / "dist"
MAX_BYTES = 200_000
# Jobs cost model quota, so a page on another site must not be able to start one.
COMPANY = {"codex": "OpenAI", "agy": "Google", "claude": "Anthropic"}
ORIGINS = {f"http://{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (PORT, 5173)}

# shortcut: one audit or claim check at a time, only the latest kept in memory; add a store if history is wanted.
_job: dict = {}
_lock = threading.Lock()


class Refused(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _audit(filename: str, source: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="cassandra-web-", ignore_cleanup_errors=True) as tmp:
        path = Path(tmp, filename)
        path.write_text(source, encoding="utf-8", newline="")
        report = audit(path, root=Path(tmp))
    report.target = filename
    return {"filename": filename, "source": source, "report": report.model_dump(mode="json")}


def _audit_file(path: str) -> dict:
    file = Path(path)
    source = file.read_bytes().removeprefix(b"\xef\xbb\xbf").decode("utf-8", "replace")
    report = audit(file)
    report.target = file.name
    return {"filename": file.name, "source": source, "report": report.model_dump(mode="json")}


def _check(report: str, contract: str) -> dict:
    return check(report, contract).model_dump(mode="json")


def _run(job: dict, work, args: tuple[str, ...]) -> None:
    try:
        update = {"status": "done", "result": work(*args)}
    except Exception as e:
        update = {"status": "error", "error": (str(e) or type(e).__name__)[:500]}
    job.update(update, seconds=round(time.monotonic() - job["started"], 1))


async def _fields(request: Request, *names: str) -> tuple:
    if request.headers.get("origin") not in ORIGINS:
        raise Refused("requests must come from the local page", 403)
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise Refused("send JSON", 415)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BYTES:
            raise Refused(f"file is larger than {MAX_BYTES // 1000} kB", 413)
    try:
        data = json.loads(body)
        return tuple(data[name] for name in names)
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Refused(f"expected {{{', '.join(names)}}}") from None


def _start(kind: str, work, args: tuple[str, ...]) -> JSONResponse:
    global _job
    with _lock:
        if _job.get("status") == "running":
            raise Refused(f"{'an audit' if _job['kind'] == 'audit' else 'a claim check'} is already running", 409)
        _job = job = {"id": uuid4().hex, "kind": kind, "status": "running", "started": time.monotonic()}
    threading.Thread(target=_run, args=(job, work, args), daemon=True).start()
    return JSONResponse({"id": job["id"]}, 202)


async def start_audit(request: Request) -> JSONResponse:
    filename, source = await _fields(request, "filename", "source")
    if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.sol", filename):
        raise Refused("filename must be letters, digits, - or _ and end in .sol")
    if not isinstance(source, str) or not source.strip():
        raise Refused("the file is empty")
    return _start("audit", _audit, (filename, source))


async def start_file_audit(request: Request) -> JSONResponse:
    """A contract inside a project on this computer, so that its imports can be found."""
    value, = await _fields(request, "path")
    value = value.strip().strip('"') if isinstance(value, str) else ""  # Windows copies a path in quotes
    if value.replace("/", "\\").startswith("\\\\") or "\0" in value or not Path(value).is_absolute() or not value.endswith(".sol"):
        raise Refused("give the full path of a .sol file on this computer")
    file = Path(value)
    if not file.is_file():
        raise Refused("there is no such file")
    if file.stat().st_size > MAX_BYTES:
        raise Refused(f"file is larger than {MAX_BYTES // 1000} kB", 413)
    return _start("audit", _audit_file, (value,))


async def start_check(request: Request) -> JSONResponse:
    report, contract = await _fields(request, "report", "contract")
    if not isinstance(report, str) or not report.strip():
        raise Refused("the report is empty")
    if not isinstance(contract, str) or not any(function_spans(contract)):
        raise Refused("no functions found in the contract")
    return _start("check", _check, (report, contract))


async def status(request: Request) -> JSONResponse:
    job, kind = _job, "audit" if request.url.path.startswith("/api/audits/") else "check"
    if job.get("id") != request.path_params["id"] or job["kind"] != kind:
        raise Refused(f"no such {kind}", 404)
    return JSONResponse({"status": job["status"], "error": job.get("error", ""),
                         "seconds": job.get("seconds", round(time.monotonic() - job["started"], 1)),
                         "result": job.get("result")})


async def config(request: Request) -> JSONResponse:
    # In order of use. The page tells the visitor who can receive the file before anything is sent.
    return JSONResponse({"live": True, "sent_to": list(dict.fromkeys(COMPANY[cli(m)] for m in models()))})


async def refused(request: Request, error: Refused) -> JSONResponse:
    return JSONResponse({"error": str(error)}, error.status)


routes = [Route("/api/config", config),
          Route("/api/audits", start_audit, methods=["POST"]), Route("/api/audits/{id}", status),
          Route("/api/file-audits", start_file_audit, methods=["POST"]),
          Route("/api/claims", start_check, methods=["POST"]), Route("/api/claims/{id}", status)]
if SITE.is_dir():
    routes.append(Mount("/", StaticFiles(directory=SITE, html=True)))
# The host check stops a hostile domain that resolves to 127.0.0.1 from reading reports.
app = Starlette(routes=routes, exception_handlers={Refused: refused}, middleware=[
    Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])])

if __name__ == "__main__":
    import uvicorn
    if not SITE.is_dir():
        print("No built page yet: run `npm install` and `npm run build` in web/. The API still works.")
    uvicorn.run(app, host=HOST, port=PORT)
