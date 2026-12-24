import subprocess
import sys

import pytest
from pydantic import BaseModel

from cassandra_audit import llm


class Answer(BaseModel):
    bug_class: str


@pytest.fixture
def fake_codex(tmp_path, monkeypatch):
    script = tmp_path / "codex.py"
    script.write_text('''
import json
import sys
import time
from pathlib import Path

args = sys.argv[1:]
assert args[0] == "exec" and args[-1] == "-"
prompt = sys.stdin.read()
if prompt == "timeout":
    time.sleep(60)
elif prompt == "error":
    print(json.dumps({"type": "error", "message": "fake Codex failed"}))
    print("unrelated warning", file=sys.stderr)
    sys.exit(3)
else:
    schema = json.loads(Path(args[args.index("--output-schema") + 1]).read_text(encoding="utf-8"))
    assert schema["required"] == ["bug_class"] and schema["additionalProperties"] is False
    Path(args[args.index("-o") + 1]).write_text(json.dumps({"bug_class": prompt}), encoding="utf-8")
    if prompt == "odd log":
        print('{"type": "turn.completed", "usage": null}')
        print('{"type": "turn.completed"')
    else:
        print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 7, "output_tokens": 3}}))
''', encoding="utf-8")
    # Use the native Python executable as the launcher for the fake, including on Windows.
    monkeypatch.setattr(llm.shutil, "which", lambda name: sys.executable if name == "codex" else None)
    popen = subprocess.Popen
    children = []

    def launch(args, *pos, **kwargs):
        if args[0] == sys.executable:
            proc = popen([args[0], str(script), *args[1:]], *pos, **kwargs)
            children.append(proc)
            return proc
        return popen(args, *pos, **kwargs)

    monkeypatch.setattr(llm.subprocess, "Popen", launch)
    yield children
    for process in children:
        if process.poll() is None:
            process.kill()
            process.communicate()


def test_offline_answer_and_usage(fake_codex):
    answer, usage = llm.complete("reentrancy", Answer)
    assert answer.bug_class == "reentrancy"
    assert usage == llm.Usage(input_tokens=7, output_tokens=3)


def test_offline_error_event_on_nonzero_exit(fake_codex):
    with pytest.raises(RuntimeError, match=r"\(3\).*fake Codex failed"):
        llm.complete("error", Answer)


def test_offline_timeout_stops_process(fake_codex):
    with pytest.raises(TimeoutError, match="LLM call exceeded"):
        llm.complete("timeout", Answer, timeout=2)
    process, = fake_codex
    assert process.poll() is not None


@pytest.mark.live
def test_structured_answer():
    answer, usage = llm.complete(
        "One word for a bug where an external call happens before the balance update.", Answer)
    assert "reentran" in answer.bug_class.lower()
    assert usage.output_tokens > 0


def test_an_odd_log_line_does_not_lose_the_answer(fake_codex):
    answer, usage = llm.complete("odd log", Answer)
    assert answer.bug_class == "odd log" and usage == llm.Usage()
