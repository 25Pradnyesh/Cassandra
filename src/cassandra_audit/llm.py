"""Structured LLM calls through the locally logged-in Codex CLI, so no API key is needed."""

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


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0


def fence_untrusted(label: str, text: str) -> str:
    """Give each untrusted prompt fragment a fresh delimiter."""
    tag = f"{label}-{uuid4().hex}"
    return f"<{tag}>\n{text}\n</{tag}>"


def complete[T: BaseModel](prompt: str, output: type[T], timeout: float = 240) -> tuple[T, Usage]:
    """Return a validated `output`. Its fields must have no defaults (strict JSON schema)."""
    # Windows looks in the current folder first, which may be the untrusted project being audited.
    os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError("codex CLI not found; install it and run `codex login`")
    schema = output.model_json_schema()
    for node in [schema, *schema.get("$defs", {}).values()]:
        if node.get("type") == "object":
            node["additionalProperties"] = False
    # Contract source is untrusted: empty working dir, no tools, no saved session.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        schema_file, answer = Path(tmp, "schema.json"), Path(tmp, "answer.json")
        schema_file.write_text(json.dumps(schema), encoding="utf-8")
        cmd = [exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
               "--ignore-user-config", "--ignore-rules", *(f"--disable={f}" for f in DISABLED),
               "-c", 'web_search="disabled"',
               "-C", tmp, "-m", os.getenv("CASSANDRA_MODEL", "gpt-6.2-sol"),
               "-c", f'model_reasoning_effort="{os.getenv("CASSANDRA_EFFORT", "medium")}"',
               "--output-schema", str(schema_file), "-o", str(answer), "-"]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8",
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
        if proc.returncode or not answer.exists():
            # The real cause is an error event on stdout; stderr is mostly warnings.
            errors = [line for line in out.splitlines() if '"error"' in line or "failed" in line]
            raise RuntimeError(f"codex exec failed ({proc.returncode}): "
                               f"{(' '.join(errors) or err or out)[-800:]}")
        usage = Usage()
        for line in out.splitlines():
            try:
                if '"turn.completed"' in line and (event := json.loads(line))["type"] == "turn.completed":
                    usage = Usage.model_validate(event["usage"])
            except (KeyError, TypeError, ValueError, ValidationError):
                pass  # an odd log line must not throw away an answer that was paid for
        return output.model_validate_json(answer.read_text(encoding="utf-8")), usage
