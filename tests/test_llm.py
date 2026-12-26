import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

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
import subprocess
import sys
import time
from pathlib import Path

args = sys.argv[1:]
assert args[0] == "exec" and args[-1] == "-"
prompt = sys.stdin.read()
if prompt == "timeout":
    time.sleep(60)
elif prompt == "stop":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    Path(args[args.index("-o") + 1]).with_name("child-pid").write_text(str(child.pid))
    time.sleep(60)
elif prompt == "error":
    print(json.dumps({"type": "item.completed", "item": {"type": "error", "message": "harmless warning"}}))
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
    assert usage == llm.Usage(input_tokens=7, output_tokens=3, model="gpt-6.2-sol")


def test_offline_error_event_on_nonzero_exit(fake_codex):
    with pytest.raises(RuntimeError, match=r"\(3\).*fake Codex failed") as e:
        llm.complete("error", Answer)
    assert "harmless" not in str(e.value)  # reports keep only the start of the message


def test_offline_timeout_stops_process(fake_codex):
    with pytest.raises(TimeoutError, match="LLM call exceeded"):
        llm.complete("timeout", Answer, timeout=2)
    process, = fake_codex
    assert process.poll() is not None


def test_offline_stop_ends_process_tree_and_blocks_more_calls(fake_codex, monkeypatch, tmp_path):
    monkeypatch.setenv("CASSANDRA_MODEL", "gpt-first,gpt-next")
    monkeypatch.setattr(llm.tempfile, "tempdir", str(tmp_path))
    cancel = llm.AuditCancellation()

    def run():
        token = llm.audit_cancellation.set(cancel)
        try:
            for _ in range(2):
                with pytest.raises(llm.AuditStopped):
                    llm.complete("stop", Answer, timeout=8)
        finally:
            llm.audit_cancellation.reset(token)

    child_handle = None
    with ThreadPoolExecutor(1) as pool:
        call = pool.submit(run)
        try:
            for _ in range(100):
                if marker := next(tmp_path.glob("*/child-pid"), None):
                    if pid := marker.read_text():
                        break
                time.sleep(0.04)
            else:
                raise AssertionError("fake CLI did not launch its child")
            if os.name == "nt":
                import win32api
                import win32event

                child_handle = win32api.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        finally:
            cancel.stop()
        try:
            call.result(4)
            process, = fake_codex
            assert process.poll() is not None
            if child_handle is not None:
                assert win32event.WaitForSingleObject(child_handle, 1000) == win32event.WAIT_OBJECT_0
        finally:
            if child_handle is not None:
                child_handle.Close()


def test_gemini_answer_is_dropped_if_a_tool_ran(monkeypatch):
    def fake(cmd, prompt, timeout, cwd):
        assert "command(*)" in cmd[cmd.index("--settings") + 1]
        step = {"step_type": "tool", "tool_name": "search_web"} if prompt == "tool" else {"step_type": "finish"}
        status = "ERROR" if prompt == "quota" else "SUCCESS"
        result = {"status": status, "error": "limit reached", "structured_output": {"bug_class": prompt},
                  "usage": {"input_tokens": 7, "output_tokens": 3}}
        return 0, f"noise\n{llm.json.dumps({'step_update': step})}\n{llm.json.dumps({'result': result})}", ""

    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-test")
    monkeypatch.setattr(llm.shutil, "which", lambda name: name)
    monkeypatch.setattr(llm, "_run", fake)
    answer, usage = llm.complete("reentrancy", Answer)
    assert (answer.bug_class, usage.input_tokens) == ("reentrancy", 7)
    with pytest.raises(RuntimeError, match="search_web"):
        llm.complete("tool", Answer)
    with pytest.raises(RuntimeError, match="limit reached"):
        llm.complete("quota", Answer)


@pytest.mark.live
def test_structured_answer():
    answer, usage = llm.complete(
        "One word for a bug where an external call happens before the balance update.", Answer)
    assert "reentran" in answer.bug_class.lower()
    assert usage.output_tokens > 0


def test_an_odd_log_line_does_not_lose_the_answer(fake_codex):
    answer, usage = llm.complete("odd log", Answer)
    assert answer.bug_class == "odd log" and usage == llm.Usage(model="gpt-6.2-sol")


def test_a_line_separator_inside_an_answer_does_not_cut_it():
    assert llm._events('{"a": "x\u2028y"}\r\nnot json\n') == [{"a": "x\u2028y"}]


def test_gemini_answer_is_kept_only_if_every_tool_was_refused(monkeypatch):
    def step(index, state, name, message=None):
        return {"step_update": {"step_type": "tool", "step_index": index, "state": state, "tool_name": name,
                                "tool_info": {"name": name, "error": message and {"message": message}}}}

    refused = "permission check failed for read_file: Permission denied. Matches user-configured deny rule."
    stopped = [step(1, "ACTIVE", "read_file"), step(1, "ERROR", "read_file", refused)]
    result = {"result": {"status": "SUCCESS", "structured_output": {"bug_class": "ok"}}}
    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-test")
    monkeypatch.setattr(llm.shutil, "which", lambda name: name)
    for events, kept in ((stopped, True), ([*stopped, step(2, "DONE", "search_web")], False),
                         ([*stopped, step(2, "ERROR", "run_command", "exit code 1")], False),
                         ([step(1, "ACTIVE", "read_file")], False)):
        monkeypatch.setattr(llm, "_run", lambda *a, e=events: (0, "\n".join(map(llm.json.dumps, [*e, result])), ""))
        if kept:
            assert llm.complete("x", Answer)[0].bug_class == "ok"
        else:
            with pytest.raises(RuntimeError, match="used tools"):
                llm.complete("x", Answer)


def test_the_next_model_is_used_only_when_a_limit_is_reached(monkeypatch):
    calls = []

    def provider(error):
        def call(prompt, schema, model, timeout, tmp):
            calls.append(model)
            if error:
                raise RuntimeError(error)
            return '{"bug_class": "ok"}', llm.Usage()
        return call

    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-x, gpt-x, claude-x")
    monkeypatch.setattr(llm, "_spent", {})
    monkeypatch.setattr(llm, "_gemini", provider("agy failed (0): Individual quota reached. Resets in 1h1m22s."))
    monkeypatch.setattr(llm, "_codex", provider("codex exec failed (1): You've hit your usage limit."))
    monkeypatch.setattr(llm, "_claude", provider(None))
    assert llm.complete("x", Answer)[0].bug_class == "ok" and calls == ["gemini-x", "gpt-x", "claude-x"]
    calls.clear()  # the spent ones are not tried again at once
    assert llm.complete("x", Answer)[0].bug_class == "ok" and calls == ["claude-x"]

    monkeypatch.setattr(llm, "_spent", {})
    monkeypatch.setattr(llm, "_gemini", provider("agy failed (1): not signed in"))
    with pytest.raises(RuntimeError, match="not signed in"):  # another problem must not be hidden
        llm.complete("x", Answer)


def test_claude_answer_usage_and_limit(monkeypatch):
    def fake(cmd, prompt, timeout, cwd):
        assert cmd[cmd.index("--tools") + 1] == "" and "--safe-mode" in cmd
        bad = prompt == "limit"
        return int(bad), llm.json.dumps({
            "type": "result", "is_error": bad, "result": "You've hit your session limit" if bad else "",
            "structured_output": None if bad else {"bug_class": prompt},
            "usage": {"input_tokens": 2, "cache_read_input_tokens": 5, "output_tokens": 3}}), ""

    monkeypatch.setenv("CASSANDRA_MODEL", "claude-test")
    monkeypatch.setattr(llm.shutil, "which", lambda name: name)
    monkeypatch.setattr(llm, "_run", fake)
    answer, usage = llm.complete("reentrancy", Answer)
    assert answer.bug_class == "reentrancy" and usage == llm.Usage(input_tokens=7, output_tokens=3, model="claude-test")
    with pytest.raises(RuntimeError, match="session limit"):
        llm.complete("limit", Answer)
