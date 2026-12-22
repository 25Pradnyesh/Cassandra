"""Structured LLM calls through the locally logged-in Codex CLI, so no API key is needed."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0


def complete[T: BaseModel](prompt: str, output: type[T], timeout: float = 240) -> tuple[T, Usage]:
    """Return a validated `output`. Its fields must have no defaults (strict JSON schema)."""
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError("codex CLI not found; install it and run `codex login`")
    schema = output.model_json_schema()
    for node in [schema, *schema.get("$defs", {}).values()]:
        if node.get("type") == "object":
            node["additionalProperties"] = False
    # Contract source is untrusted: empty working dir, read-only sandbox, no saved session.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        schema_file, answer = Path(tmp, "schema.json"), Path(tmp, "answer.json")
        schema_file.write_text(json.dumps(schema), encoding="utf-8")
        cmd = [exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
               "-C", tmp, "-m", os.getenv("SENTINEL_MODEL", "gpt-6.2-sol"),
               "-c", f'model_reasoning_effort="{os.getenv("SENTINEL_EFFORT", "medium")}"',
               "--output-schema", str(schema_file), "-o", str(answer), "-"]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            out, err = proc.communicate(prompt, timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "nt":  # codex is a .cmd shim; killing only the shim leaves node running
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
            proc.kill()
            proc.communicate()
            raise TimeoutError(f"LLM call exceeded {timeout}s") from None
        if proc.returncode or not answer.exists():
            raise RuntimeError(f"codex exec failed ({proc.returncode}): {(err or out)[-800:]}")
        usage = Usage()
        for line in out.splitlines():
            if line.startswith("{") and (event := json.loads(line)).get("type") == "turn.completed":
                usage = Usage.model_validate(event.get("usage", {}))
        return output.model_validate_json(answer.read_text(encoding="utf-8")), usage
