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

HOST, PORT = "127.0.0.1", 8765
SITE = Path(__file__).resolve().parents[2] / "web" / "dist"
MAX_BYTES = 200_000
# Audits cost model quota, so a page on another site must not be able to start one.
ORIGINS = {f"http://{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (PORT, 5173)}

# shortcut: one audit at a time, only the latest kept in memory; add a store if history is wanted.
_job: dict = {}
_lock = threading.Lock()


def _run(job: dict, filename: str, source: str) -> None:
    try:
        with tempfile.TemporaryDirectory(prefix="cassandra-web-", ignore_cleanup_errors=True) as tmp:
            path = Path(tmp, filename)
            path.write_text(source, encoding="utf-8", newline="")
            report = audit(path)
        report.target = filename
        update = {"status": "done", "result": {
            "filename": filename, "source": source, "report": report.model_dump(mode="json")}}
    except Exception as e:
        update = {"status": "error", "error": f"{type(e).__name__}: {e}"[:500]}
    job.update(update, seconds=round(time.monotonic() - job["started"], 1))


async def start(request: Request) -> JSONResponse:
    def refuse(message: str, status: int = 400) -> JSONResponse:
        return JSONResponse({"error": message}, status)

    if request.headers.get("origin") not in ORIGINS:
        return refuse("requests must come from the local page", 403)
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        return refuse("send JSON", 415)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BYTES:
            return refuse(f"file is larger than {MAX_BYTES // 1000} kB", 413)
    try:
        data = json.loads(body)
        filename, source = data["filename"], data["source"]
    except (ValueError, KeyError, TypeError):
        return refuse("expected {filename, source}")
    if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.sol", filename):
        return refuse("filename must be letters, digits, - or _ and end in .sol")
    if not isinstance(source, str) or not source.strip():
        return refuse("the file is empty")
    global _job
    with _lock:
        if _job.get("status") == "running":
            return refuse("an audit is already running", 409)
        _job = job = {"id": uuid4().hex, "status": "running", "started": time.monotonic()}
    threading.Thread(target=_run, args=(job, filename, source), daemon=True).start()
    return JSONResponse({"id": job["id"]}, 202)


async def status(request: Request) -> JSONResponse:
    job = _job
    if job.get("id") != request.path_params["id"]:
        return JSONResponse({"error": "no such audit"}, 404)
    return JSONResponse({"status": job["status"], "error": job.get("error", ""),
                         "seconds": job.get("seconds", round(time.monotonic() - job["started"], 1)),
                         "result": job.get("result")})


async def config(request: Request) -> JSONResponse:
    return JSONResponse({"live": True})


routes = [Route("/api/config", config), Route("/api/audits", start, methods=["POST"]),
          Route("/api/audits/{id}", status)]
if SITE.is_dir():
    routes.append(Mount("/", StaticFiles(directory=SITE, html=True)))
# The host check stops a hostile domain that resolves to 127.0.0.1 from reading reports.
app = Starlette(routes=routes, middleware=[
    Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])])

if __name__ == "__main__":
    import uvicorn
    if not SITE.is_dir():
        print("No built page yet: run `npm install` and `npm run build` in web/. The API still works.")
    uvicorn.run(app, host=HOST, port=PORT)
