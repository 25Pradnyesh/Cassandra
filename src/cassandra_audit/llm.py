"""Structured LLM calls through the locally logged-in Codex or Antigravity (Gemini) CLI, so no API key is needed."""

import contextlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ValidationError

# Tools the auditor never needs. Without a shell, text inside a contract cannot make the model
# touch this machine; it also cuts the fixed prompt overhead.
DISABLED = ["shell_tool", "plugins", "remote_plugin", "apps", "browser_use", "browser_use_external",
            "in_app_browser", "computer_use", "image_generation", "multi_agent", "goals",
            "code_mode_host", "tool_suggest", "sleep_tool", "hooks", "shell_snapshot"]
# Antigravity has no switch that removes its tools, so these are denied for the session and `_gemini`
# throws away an answer that used any other one. shortcut: a web search still runs before it is seen,
# so prefer Codex for contracts you do not trust until agy can turn tools off.
DENIED = {"permissions": {"deny": [f"{tool}(*)" for tool in (
    "command", "read_file", "write_file", "read_url", "execute_url", "mcp")]}}


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0


def fence_untrusted(label: str, text: str) -> str:
    """Give each untrusted prompt fragment a fresh delimiter."""
    tag = f"{label}-{uuid4().hex}"
    return f"<{tag}>\n{text}\n</{tag}>"


def _run(cmd: list[str], prompt: str, timeout: float, cwd: str) -> tuple[int, str, str]:
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=cwd,
                            errors="replace", start_new_session=os.name != "nt")
    try:
        out, err = proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        # codex is a shim; killing only the shim leaves node running
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
        proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):  # a surviving child may hold the pipes
            proc.communicate(timeout=10)
        raise TimeoutError(f"LLM call exceeded {timeout}s") from None
    return proc.returncode, out, err


def _events(out: str) -> list[dict]:
    """The JSON lines of a log. An odd line must not throw away an answer that was paid for."""
    events = []
    for line in out.splitlines():
        with contextlib.suppress(ValueError):
            if isinstance(event := json.loads(line), dict):
                events.append(event)
    return events


def _codex(prompt: str, schema: dict, model: str, timeout: float, tmp: str) -> tuple[str, Usage]:
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError("codex CLI not found; install it and run `codex login`")
    schema_file, answer = Path(tmp, "schema.json"), Path(tmp, "answer.json")
    schema_file.write_text(json.dumps(schema), encoding="utf-8")
    code, out, err = _run([
        exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
        "--ignore-user-config", "--ignore-rules", *(f"--disable={f}" for f in DISABLED),
        "-c", 'web_search="disabled"', "-C", tmp, "-m", model,
        "-c", f'model_reasoning_effort="{os.getenv("CASSANDRA_EFFORT", "medium")}"',
        "--output-schema", str(schema_file), "-o", str(answer), "-"], prompt, timeout, tmp)
    if code or not answer.exists():
        # The real cause is an error event on stdout; stderr is mostly warnings.
        errors = [line for line in out.splitlines() if '"error"' in line or "failed" in line]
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
    code, out, err = _run([
        exe, "--model", model, "--sandbox", "--disable-slash-commands", "--output-format", "stream-json",
        "--json-schema", json.dumps(schema), "--settings", json.dumps(DENIED)], prompt, timeout, tmp)
    events = _events(out)
    steps = [e["step_update"] for e in events if isinstance(e.get("step_update"), dict)]
    if used := sorted({str(s.get("tool_name")) for s in steps if s.get("step_type") == "tool"}):
        raise RuntimeError(f"answer thrown away: the model used tools ({', '.join(used)})")
    result = next((e["result"] for e in reversed(events) if isinstance(e.get("result"), dict)), {})
    if code or result.get("status") != "SUCCESS" or result.get("structured_output") is None:
        raise RuntimeError(f"agy failed ({code}): {(result.get('error') or err or out)[-800:]}")
    usage = Usage()
    with contextlib.suppress(ValidationError):
        usage = Usage.model_validate(result.get("usage"))
    return json.dumps(result["structured_output"]), usage


def complete[T: BaseModel](prompt: str, output: type[T], timeout: float | None = None) -> tuple[T, Usage]:
    """Return a validated `output`. Its fields must have no defaults (strict JSON schema)."""
    # Windows looks in the current folder first, which may be the untrusted project being audited.
    os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")
    model = os.getenv("CASSANDRA_MODEL", "gpt-6.2-sol")
    timeout = timeout or float(os.getenv("CASSANDRA_TIMEOUT", "240"))
    schema = output.model_json_schema()
    for node in [schema, *schema.get("$defs", {}).values()]:
        if node.get("type") == "object":
            node["additionalProperties"] = False
    # Contract source is untrusted: empty working dir, no tools, no saved session.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        call = _gemini if model.startswith("gemini") else _codex
        answer, usage = call(prompt, schema, model, timeout, tmp)
        return output.model_validate_json(answer), usage
