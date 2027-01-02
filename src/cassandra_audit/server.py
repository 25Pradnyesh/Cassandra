"""Local web app: uv run cassandra serve, then open http://127.0.0.1:8765"""

import json
import math
import re
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from cassandra_audit._chat_api import api_base, api_host
from cassandra_audit.agents.graph import STEPS, audit
from cassandra_audit.claims import check
from cassandra_audit.llm import AuditCancellation, cli, models
from cassandra_audit.project import decode
from cassandra_audit.schema import Report
from cassandra_audit.solidity import function_spans

HOST, PORT = "127.0.0.1", 8765
ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "web" / "dist"
REPORTS = ROOT / "data" / "cache" / "reports"
REPORT_LIMIT = 20
REPORT_ID = re.compile(r"[0-9a-f]{32}")
MAX_BYTES = 200_000
# Jobs cost model quota, so a page on another site must not be able to start one.
COMPANY = {"codex": "OpenAI", "agy": "Google", "claude": "Anthropic"}
ORIGINS = {f"http://{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (PORT, 5173)}

# shortcut: one job at a time, with only the latest job's status kept in memory.
_job: dict = {}
_lock = threading.Lock()


class Refused(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class SavedReport(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str
    time: AwareDatetime
    filename: str
    source: str
    report: Report


def _read_report(path: Path) -> SavedReport | None:
    if not REPORT_ID.fullmatch(path.name):
        return None
    try:
        if path.is_symlink() or not path.is_file():
            return None
        saved = SavedReport.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        return None
    if saved.id == path.name and math.isfinite(saved.report.seconds):
        return saved
    return None


def _saved_reports() -> list[SavedReport]:
    try:
        paths = list(REPORTS.iterdir())
    except OSError:
        return []
    reports = [saved for path in paths if (saved := _read_report(path)) is not None]
    return sorted(reports, key=lambda saved: saved.time, reverse=True)


def _save_report(key: str, result: dict) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    saved = {"id": key, "time": datetime.now(UTC).isoformat(), **result}
    tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=REPORTS, suffix=".tmp", delete=False)
    path = Path(tmp.name)
    try:
        with tmp:
            json.dump(saved, tmp, allow_nan=False)
        path.replace(REPORTS / key)
    finally:
        path.unlink(missing_ok=True)
    for old in _saved_reports()[REPORT_LIMIT:]:
        try:
            (REPORTS / old.id).unlink()
        except OSError:
            continue


def _audit(filename: str, source: str, *, on_step, cancel) -> dict:
    with tempfile.TemporaryDirectory(prefix="cassandra-web-", ignore_cleanup_errors=True) as tmp:
        path = Path(tmp, filename)
        path.write_text(source, encoding="utf-8", newline="")
        report = audit(path, root=Path(tmp), on_step=on_step, cancel=cancel)
    report.target = filename
    return {"filename": filename, "source": source, "report": report.model_dump(mode="json")}


def _audit_file(path: str, *, on_step, cancel) -> dict:
    file = Path(path)
    source = decode(file.read_bytes(), "replace")
    report = audit(file, on_step=on_step, cancel=cancel)
    report.target = file.name
    return {"filename": file.name, "source": source, "report": report.model_dump(mode="json")}


def _check(report: str, contract: str) -> dict:
    return check(report, contract).model_dump(mode="json")


def _run(job: dict, work, args: tuple[str, ...]) -> None:
    def finished(step: str) -> None:
        with _lock:
            if job["status"] == "running":
                job["finished_steps"].append(step)

    cancel = job.get("cancel")
    try:
        result = work(*args, on_step=finished, cancel=cancel) if cancel else work(*args)
        update = {"status": "done", "result": result}
    except Exception as e:
        update = {"status": "error", "error": (str(e) or type(e).__name__)[:500]}
    with _lock:
        if job["status"] == "stopping":
            update = {"status": "stopped"}
        elif cancel and update["status"] == "done":
            try:
                _save_report(job["id"], update["result"])
            except Exception:
                # The finished result is still available in memory.
                pass
        job.update(update, seconds=round(time.monotonic() - job["started"], 1))


def _local_origin(request: Request) -> None:
    if request.headers.get("origin") not in ORIGINS:
        raise Refused("requests must come from the local page", 403)


async def _fields(request: Request, *names: str, body_limit: int = MAX_BYTES) -> tuple:
    _local_origin(request)
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise Refused("send JSON", 415)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > body_limit:
            raise Refused(f"file is larger than {MAX_BYTES // 1000} kB", 413)
        body += chunk
    try:
        data = json.loads(body)
        return tuple(data[name] for name in names)
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Refused(f"expected {{{', '.join(names)}}}") from None


def _start(kind: str, work, args: tuple[str, ...]) -> JSONResponse:
    global _job
    with _lock:
        if _job.get("status") in ("running", "stopping"):
            raise Refused(f"{'an audit' if _job['kind'] == 'audit' else 'a claim check'} is already running", 409)
        _job = job = {"id": uuid4().hex, "kind": kind, "status": "running", "started": time.monotonic()}
        if kind == "audit":
            job.update(cancel=AuditCancellation(), finished_steps=[])
    threading.Thread(target=_run, args=(job, work, args), daemon=True).start()
    return JSONResponse({"id": job["id"]}, 202)


def _check_size(text: str) -> None:
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        raise Refused("the file must be valid UTF-8") from None
    if size > MAX_BYTES:
        raise Refused(f"file is larger than {MAX_BYTES // 1000} kB", 413)


async def start_audit(request: Request) -> JSONResponse:
    # JSON can use six bytes for each escaped ASCII byte, plus the filename and field names.
    filename, source = await _fields(request, "filename", "source", body_limit=6 * MAX_BYTES + 1024)
    if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.sol", filename):
        raise Refused("filename must be letters, digits, - or _ and end in .sol")
    if not isinstance(source, str):
        raise Refused("the file is empty")
    _check_size(source)
    if not source.strip():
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
    report, contract = await _fields(request, "report", "contract", body_limit=12 * MAX_BYTES + 1024)
    for text in (report, contract):
        if isinstance(text, str):
            _check_size(text)
    if not isinstance(report, str) or not report.strip():
        raise Refused("the report is empty")
    if not isinstance(contract, str) or not any(function_spans(contract)):
        raise Refused("no functions found in the contract")
    return _start("check", _check, (report, contract))


async def status(request: Request) -> JSONResponse:
    kind = "audit" if request.url.path.startswith("/api/audits/") else "check"
    with _lock:
        job = _job
        if job.get("id") != request.path_params["id"] or job["kind"] != kind:
            raise Refused(f"no such {kind}", 404)
        answer = {"status": job["status"], "error": job.get("error", ""),
                  "seconds": job.get("seconds", round(time.monotonic() - job["started"], 1)),
                  "result": job.get("result")}
        if kind == "audit":
            answer.update(finished_steps=list(job["finished_steps"]), total_steps=len(STEPS))
    return JSONResponse(answer)


async def stop_audit(request: Request) -> JSONResponse:
    _local_origin(request)
    with _lock:
        job = _job
        if job.get("id") != request.path_params["id"]:
            raise Refused("no such audit", 404)
        if job["kind"] != "audit":
            raise Refused("claim checks cannot be stopped", 409)
        if job["status"] == "running":
            job["cancel"].stop()
            job["status"] = "stopping"
        if job["status"] in ("stopping", "stopped"):
            return JSONResponse({"status": job["status"]}, 202 if job["status"] == "stopping" else 200)
        raise Refused("the audit has already ended", 409)


def list_reports(request: Request) -> JSONResponse:
    with _lock:
        reports = _saved_reports()
    return JSONResponse([
        {"id": saved.id, "filename": saved.filename, "time": saved.time.isoformat(),
         "findings": len(saved.report.findings), "coverage_checked": sum(row.checked for row in saved.report.coverage),
         "coverage_total": len(saved.report.coverage)}
        for saved in reports
    ], headers={"Cache-Control": "no-store"})


def saved_report(request: Request) -> JSONResponse:
    delete = request.method == "DELETE"
    if delete:
        _local_origin(request)
    key = request.path_params["id"]
    if not REPORT_ID.fullmatch(key):
        raise Refused("no such report", 404)
    path = REPORTS / key
    with _lock:
        saved = _read_report(path)
        if saved is None:
            raise Refused("no such report", 404)
        if delete:
            try:
                path.unlink()
            except FileNotFoundError:
                raise Refused("no such report", 404) from None
            except OSError:
                raise Refused("could not delete the report", 409) from None
            return JSONResponse({"deleted": key})
    return JSONResponse(saved.model_dump(mode="json", exclude={"id", "time"}), headers={"Cache-Control": "no-store"})


async def config(request: Request) -> JSONResponse:
    # In order of use. The page tells the visitor who can receive the file before anything is sent.
    if base := api_base():
        try:
            host = api_host(base)
        except ValueError:
            return JSONResponse({"live": False, "sent_to": []})
        return JSONResponse({"live": True, "sent_to": [host]})
    return JSONResponse({"live": True, "sent_to": list(dict.fromkeys(COMPANY[cli(m)] for m in models()))})


async def refused(request: Request, error: Refused) -> JSONResponse:
    return JSONResponse({"error": str(error)}, error.status)


routes = [Route("/api/config", config),
          Route("/api/audits", start_audit, methods=["POST"]), Route("/api/audits/{id}", status),
          Route("/api/audits/{id}", stop_audit, methods=["DELETE"]),
          Route("/api/file-audits", start_file_audit, methods=["POST"]),
          Route("/api/claims", start_check, methods=["POST"]), Route("/api/claims/{id}", status),
          Route("/api/reports", list_reports), Route("/api/reports/{id}", saved_report, methods=["GET", "DELETE"])]
if SITE.is_dir():
    routes.append(Mount("/", StaticFiles(directory=SITE, html=True)))
# The host check stops a hostile domain that resolves to 127.0.0.1 from reading reports.
app = Starlette(routes=routes, exception_handlers={Refused: refused}, middleware=[
    Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])])

def main() -> None:
    import uvicorn
    if not SITE.is_dir():
        print("No built page yet. Run `uv run cassandra setup` with Node installed. The API still works.")
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
