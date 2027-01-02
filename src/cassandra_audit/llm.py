"""Structured LLM calls through a signed-in CLI or a chat completions API."""

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from contextvars import ContextVar
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from cassandra_audit import _chat_api
from cassandra_audit._chat_api import SPENT

# Tools the auditor never needs. Without a shell, text inside a contract cannot make the model
# touch this machine; it also cuts the fixed prompt overhead.
DISABLED = ["shell_tool", "plugins", "remote_plugin", "apps", "browser_use", "browser_use_external",
            "in_app_browser", "computer_use", "image_generation", "multi_agent", "goals",
            "code_mode_host", "tool_suggest", "sleep_tool", "hooks", "shell_snapshot"]
# Antigravity has no switch that removes its tools, so these are denied for the session and `_gemini`
# throws away an answer if any other one ran. shortcut: a web search still runs before it is seen,
# so prefer Codex for contracts you do not trust until agy can turn tools off.
DENIED = {"permissions": {"deny": [f"{tool}(*)" for tool in (
    "command", "read_file", "write_file", "read_url", "execute_url", "mcp")]}}

# Codex adds its own coding instructions and a list of skills to every call, 7,700 tokens the auditor never uses.
INSTRUCTIONS = "You are a smart contract auditor. Follow the user's message and answer in the requested JSON format."

AGY_LIMIT = 180_000  # bytes; agy 1.6.7 drops the rest of a longer prompt, at about 190,000, and reports success
SKIP_FOR = 900  # seconds before a model that ran out is tried again
_spent: dict[tuple[str, str], float] = {}  # (API base or empty for CLI, model) -> when to try it again


class AuditStopped(Exception):
    pass


class _TooLong(RuntimeError):
    """This model cannot read the whole prompt, another one may."""


class AuditCancellation:
    def __init__(self):
        self.stopped = Event()
        self.launch = Lock()

    def stop(self) -> None:
        with self.launch:
            self.stopped.set()

    def check(self) -> None:
        if self.stopped.is_set():
            raise AuditStopped("Audit stopped")


audit_cancellation: ContextVar[AuditCancellation | None] = ContextVar("audit_cancellation", default=None)


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""


def fence_untrusted(label: str, text: str) -> str:
    """Give each untrusted prompt fragment a fresh delimiter."""
    tag = f"{label}-{uuid4().hex}"
    return f"<{tag}>\n{text}\n</{tag}>"


def _run(cmd: list[str], prompt: str, timeout: float, cwd: str) -> tuple[int, str, str]:
    cancel = audit_cancellation.get()
    job = None
    if cancel and os.name == "nt":
        from cassandra_audit.mcp_server._process import resume_in_job, windows_job

        job = windows_job()
    try:
        with cancel.launch if cancel else contextlib.nullcontext():
            if cancel:
                cancel.check()
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=cwd,
                                    errors="replace", start_new_session=os.name != "nt",
                                    creationflags=0x00000004 if job is not None else 0)  # CREATE_SUSPENDED
            if job is not None:
                try:
                    resume_in_job(proc, job)
                except Exception:
                    proc.kill()
                    proc.communicate()
                    raise
        return _communicate(proc, prompt, timeout, cancel, job)
    finally:
        if job is not None:
            job.Close()


def _communicate(proc, prompt: str, timeout: float, cancel: AuditCancellation | None, job) -> tuple[int, str, str]:
    killed = False

    def kill():
        nonlocal killed
        if killed:
            return
        killed = True
        # codex is a shim; killing only the shim leaves node running
        if job is not None:
            import win32job

            win32job.TerminateJobObject(job, 1)
        elif os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
        proc.kill()

    finished = Event() if cancel else None

    def watch():
        while not finished.wait(0.05):
            if cancel.stopped.is_set():
                kill()
                return

    watcher = Thread(target=watch) if cancel else None
    if watcher:
        watcher.start()
    try:
        try:
            out, err = proc.communicate(prompt, timeout=timeout)
        finally:
            if watcher:
                finished.set()
                watcher.join()
    except subprocess.TimeoutExpired:
        kill()
        with contextlib.suppress(subprocess.TimeoutExpired):  # a surviving child may hold the pipes
            proc.communicate(timeout=10)
        if cancel:
            cancel.check()
        raise TimeoutError(f"LLM call exceeded {timeout}s") from None
    if cancel:
        if cancel.stopped.is_set():
            kill()
        cancel.check()
    return proc.returncode, out, err


def _events(out: str) -> list[dict]:
    """The JSON lines of a log. An odd line must not throw away an answer that was paid for."""
    events = []
    for line in out.split("\n"):  # splitlines would also cut at U+2028, which JSON text may hold
        with contextlib.suppress(ValueError):
            if isinstance(event := json.loads(line), dict):
                events.append(event)
    return events


def _codex(prompt: str, schema: dict, model: str, timeout: float, tmp: str) -> tuple[str, Usage]:
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError("codex CLI not found; install it and run `codex login`")
    schema_file, answer, instructions = (Path(tmp, name) for name in ("schema.json", "answer.json", "instructions.md"))
    schema_file.write_text(json.dumps(schema), encoding="utf-8")
    instructions.write_text(INSTRUCTIONS, encoding="utf-8")
    code, out, err = _run([
        exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
        "--ignore-user-config", "--ignore-rules", *(f"--disable={f}" for f in DISABLED),
        "-c", 'web_search="disabled"', "-C", tmp, "-m", model,
        "-c", f"model_instructions_file={json.dumps(str(instructions))}", "-c", "skills.include_instructions=false",
        "-c", "include_permissions_instructions=false", "-c", "include_environment_context=false",
        "-c", "agents.enabled=false",
        "-c", f'model_reasoning_effort="{os.getenv("CASSANDRA_EFFORT", "medium")}"',
        "--output-schema", str(schema_file), "-o", str(answer), "-"], prompt, timeout, tmp)
    if code or not answer.exists():
        # The real cause is an error event on stdout; stderr and "item" events are mostly warnings.
        errors = [line for line in out.splitlines()
                  if ('"error"' in line or "failed" in line) and '"item.completed"' not in line]
        raise RuntimeError(f"codex exec failed ({code}): {(' '.join(errors) or err or out)[-800:]}")
    usage = Usage()
    for event in _events(out):
        if event.get("type") == "turn.completed":
            with contextlib.suppress(ValidationError):
                usage = Usage.model_validate(event.get("usage"))
    return answer.read_text(encoding="utf-8"), usage


def _gemini(prompt: str, schema: dict, model: str, timeout: float, tmp: str) -> tuple[str, Usage]:
    exe = shutil.which("agy")
    if not exe:
        raise RuntimeError("agy (Antigravity) CLI not found; install it and run `agy login`")
    # Without this it answers in prose, and the turn that turns prose into JSON often returns empty lists.
    prompt += f"\nYour whole answer is one JSON object that fits this schema, without any other text:\n{json.dumps(schema)}"
    if len(prompt.encode()) > AGY_LIMIT:
        raise _TooLong("this is too long for agy, which would cut it off; use a Codex or Claude model")
    code, out, err = _run([
        exe, "--model", model, "--sandbox", "--disable-slash-commands", "--output-format", "stream-json",
        "--json-schema", json.dumps(schema), "--settings", json.dumps(DENIED)], prompt, timeout, tmp)
    events = _events(out)
    steps = [e["step_update"] for e in events if isinstance(e.get("step_update"), dict)]
    # An attempt that our deny rule stopped changed nothing and showed the model nothing.
    refused = {s.get("step_index") for s in steps if s.get("state") == "ERROR" and
               str(((s.get("tool_info") or {}).get("error") or {}).get("message")).endswith("Matches user-configured deny rule.")}
    if used := sorted({str(s.get("tool_name")) for s in steps
                       if s.get("step_type") == "tool" and s.get("step_index") not in refused}):
        raise RuntimeError(f"answer thrown away: the model used tools ({', '.join(used)})")
    result = next((e["result"] for e in reversed(events) if isinstance(e.get("result"), dict)), {})
    if code or result.get("status") != "SUCCESS" or result.get("structured_output") is None:
        raise RuntimeError(f"agy failed ({code}): {(result.get('error') or err or out)[-800:]}")
    usage = Usage()
    with contextlib.suppress(ValidationError):
        usage = Usage.model_validate(result.get("usage"))
    return json.dumps(result["structured_output"]), usage


def _claude(prompt: str, schema: dict, model: str, timeout: float, tmp: str) -> tuple[str, Usage]:
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("claude CLI not found; install Claude Code and run `claude auth login`")
    code, out, err = _run([
        exe, "-p", "--model", model, "--effort", os.getenv("CASSANDRA_EFFORT", "medium"), "--tools", "",
        "--safe-mode", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
        "--output-format", "json", "--json-schema", json.dumps(schema)], prompt, timeout, tmp)
    result = next((e for e in reversed(_events(out)) if e.get("type") == "result"), {})
    if code or result.get("is_error") or result.get("structured_output") is None:
        raise RuntimeError(f"claude failed ({code}): {str(result.get('result') or err or out)[-800:]}")
    used = result.get("usage") or {}
    usage = Usage()
    with contextlib.suppress(ValidationError, TypeError):
        usage = Usage(output_tokens=used.get("output_tokens", 0), input_tokens=sum(used.get(k) or 0 for k in (
            "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")))
    return json.dumps(result["structured_output"]), usage


def _api(prompt: str, schema: dict, model: str, timeout: float, tmp: str) -> tuple[str, Usage]:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": schema},
        },
    }
    if effort := os.getenv("CASSANDRA_EFFORT"):
        body["reasoning_effort"] = effort
    code, out, _ = _run([sys.executable, "-I", str(Path(_chat_api.__file__).resolve()), str(timeout)],
                        json.dumps(body), timeout, tmp)
    if code:
        raise RuntimeError("The chat API worker failed.")
    result = json.loads(out)
    if "error" in result:
        error = _chat_api.QuotaReached if result.get("quota") else RuntimeError
        raise error(result["error"])
    return result["answer"], Usage(input_tokens=result["prompt_tokens"], output_tokens=result["completion_tokens"])


def models() -> list[str]:
    """CASSANDRA_MODEL: one model, or several separated by commas, the next used when a plan's limit is reached."""
    return [m.strip() for m in os.getenv("CASSANDRA_MODEL", "").split(",") if m.strip()] or ["gpt-6.2-sol"]


def cli(model: str) -> str:
    return "agy" if model.startswith("gemini") else "claude" if model.startswith("claude") else "codex"


def all_models_spent() -> bool:
    base, now = _chat_api.api_base(), time.monotonic()
    return all(_spent.get((base, model), 0) > now for model in models())


def complete[T: BaseModel](prompt: str, output: type[T], timeout: float | None = None) -> tuple[T, Usage]:
    """Return a validated `output`. Its fields must have no defaults (strict JSON schema)."""
    # Windows looks in the current folder first, which may be the untrusted project being audited.
    os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")
    timeout = timeout or float(os.getenv("CASSANDRA_TIMEOUT", "240"))
    schema = output.model_json_schema()
    for node in [schema, *schema.get("$defs", {}).values()]:
        if node.get("type") == "object":
            node["additionalProperties"] = False
    cancel = audit_cancellation.get()
    base = _chat_api.api_base()
    chain = models()
    left = [m for m in chain if _spent.get((base, m), 0) <= time.monotonic()] or chain
    for i, model in enumerate(left):
        if cancel:
            cancel.check()
        call = _api if base else {"agy": _gemini, "claude": _claude, "codex": _codex}[cli(model)]
        try:
            # Contract source is untrusted: empty working dir, no tools, no saved session.
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                answer, usage = call(prompt, schema, model, timeout, tmp)
        except RuntimeError as e:
            quota = isinstance(e, _chat_api.QuotaReached) if base else SPENT.search(str(e))
            too_long = isinstance(e, _TooLong)
            if quota:
                _spent[base, model] = time.monotonic() + SKIP_FOR
            if i + 1 == len(left) or not (quota or too_long):
                raise
            print(f"{model} {'cannot read a prompt this long' if too_long else 'is busy or has reached its limit'}, "
                  f"using {left[i + 1]}", file=sys.stderr)
        else:
            usage.model = model
            try:
                return output.model_validate_json(answer), usage
            except ValidationError:
                if base:
                    raise RuntimeError("The chat API answer did not match the schema.") from None
                raise
    raise AssertionError("unreachable")
