import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, suppress
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

import pytest
from pydantic import BaseModel

from cassandra_audit import _chat_api, llm


class Answer(BaseModel):
    bug_class: str


@pytest.fixture(autouse=True)
def cli_by_default(monkeypatch, request):
    if not request.node.get_closest_marker("live"):
        monkeypatch.setenv("CASSANDRA_API_URL", "  ")


def _api_answer(content='{"bug_class": "reentrancy"}', **usage):
    return {"choices": [{"message": {"content": content}, "finish_reason": "stop"}], "usage": usage}


@pytest.fixture
def api_server(monkeypatch):
    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-api")
    for name in ("CASSANDRA_API_KEY", "CASSANDRA_EFFORT"):
        monkeypatch.delenv(name, raising=False)

    def unexpected_cli(*args):
        pytest.fail("API mode must not select a CLI")

    monkeypatch.setattr(llm, "cli", unexpected_cli)
    with ExitStack() as cleanup:
        def start(reply):
            requests = []

            class Handler(BaseHTTPRequestHandler):
                def do_POST(self):
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                    requests.append((self.path, self.headers, body))
                    status, headers, response = reply(body)
                    with suppress(ConnectionError):
                        self.send_response(status)
                        for name, value in headers.items():
                            self.send_header(name, value)
                        self.end_headers()
                        self.wfile.write(response if isinstance(response, bytes) else json.dumps(response).encode())

                do_GET = do_POST  # A redirect might change the method.
                do_CONNECT = do_POST

                def log_message(self, *args):
                    pass

            server = cleanup.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
            thread.start()
            cleanup.callback(thread.join)
            cleanup.callback(server.shutdown)
            base = f"http://127.0.0.1:{server.server_port}/v1"
            monkeypatch.setenv("CASSANDRA_API_URL", base + "/")
            return base, requests

        yield start


def test_api_request_and_validated_answer(api_server, monkeypatch):
    _, requests = api_server(lambda body: (200, {}, _api_answer(prompt_tokens=7, completion_tokens=3)))
    monkeypatch.setenv("CASSANDRA_API_KEY", "local-test-key")
    monkeypatch.setenv("CASSANDRA_EFFORT", "low")
    answer, usage = llm.complete("contract Café {}", Answer)
    assert answer == Answer(bug_class="reentrancy")
    assert usage == llm.Usage(input_tokens=7, output_tokens=3, model="gemini-api")
    (path, headers, body), = requests
    assert path == "/v1/chat/completions"
    assert headers["Authorization"] == "Bearer local-test-key"
    assert headers["Content-Type"] == "application/json"
    schema = Answer.model_json_schema()
    schema["additionalProperties"] = False
    assert body == {
        "model": "gemini-api", "messages": [{"role": "user", "content": "contract Café {}"}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
        "reasoning_effort": "low",
    }


def test_api_without_key_keeps_answer_with_odd_usage(api_server, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-key")
    _, requests = api_server(lambda body: (200, {}, _api_answer(prompt_tokens=[], completion_tokens=3)))
    answer, usage = llm.complete("contract A {}", Answer)
    assert answer.bug_class == "reentrancy"
    assert usage == llm.Usage(output_tokens=3, model="gemini-api")
    (_, headers, body), = requests
    assert "Authorization" not in headers and "reasoning_effort" not in body


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_api_refuses_redirect_without_contacting_target(api_server, monkeypatch, status):
    target, reached = api_server(lambda body: (200, {}, _api_answer()))
    _, requests = api_server(lambda body: (status, {"Location": target}, b""))
    monkeypatch.setenv("CASSANDRA_API_KEY", "local-test-key")
    with pytest.raises(RuntimeError, match="redirect was refused"):
        llm.complete("contract A {}", Answer)
    assert len(requests) == 1 and reached == []


@pytest.mark.parametrize("status, message, tries", [
    (429, "try again", 5), (503, "busy", 5), (400, "insufficient_quota", 1),
    (429, "insufficient_quota", 1), (503, "billing_hard_limit_reached", 1),
])
def test_api_limit_moves_to_next_model(api_server, monkeypatch, status, message, tries):
    # A permanent quota response must move on even if the server asks us to wait a minute.
    headers = {"Retry-After": "60" if tries == 1 else "0"}
    _, requests = api_server(lambda body: (status, headers, {"error": message}) if body["model"] == "gemini-api"
                             else (200, {}, _api_answer()))
    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-api,claude-api")
    monkeypatch.setattr(llm, "_spent", {})
    assert llm.complete("contract A {}", Answer, timeout=10)[1].model == "claude-api"
    assert [body["model"] for _, _, body in requests] == ["gemini-api"] * tries + ["claude-api"]


def test_a_busy_api_is_not_called_out_of_quota(api_server):
    api_server(lambda body: (503, {"Retry-After": "0"}, {"error": "busy"}))
    with pytest.raises(RuntimeError, match="stayed unavailable"):
        llm.complete("contract A {}", Answer, timeout=10)


def test_unknown_billing_model_does_not_trigger_fallback(api_server, monkeypatch):
    _, requests = api_server(lambda body: (400, {}, {"error": {"message": "Unknown model billing-assistant"}})
                             if body["model"] == "billing-assistant" else (200, {}, _api_answer()))
    monkeypatch.setenv("CASSANDRA_MODEL", "billing-assistant,claude-api")
    monkeypatch.setattr(llm, "_spent", {})
    with pytest.raises(RuntimeError, match="HTTP 400. Unknown model billing-assistant"):
        llm.complete("contract A {}", Answer)
    assert [body["model"] for _, _, body in requests] == ["billing-assistant"]


def test_api_wait_longer_than_the_time_limit_moves_to_next_model(api_server, monkeypatch):
    _, requests = api_server(lambda body: (429, {"Retry-After": "60"}, {"error": "try again"})
                             if body["model"] == "gemini-api" else (200, {}, _api_answer()))
    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-api,claude-api")
    monkeypatch.setattr(llm, "_spent", {})
    assert llm.complete("contract A {}", Answer, timeout=20)[1].model == "claude-api"
    assert len(requests) == 2


@pytest.mark.parametrize("retry_after, expected", [
    (["3", formatdate(1020, usegmt=True), "3600", formatdate(999, usegmt=True)], [3, 20, 60, 0]),
    ([None, "invalid", None, None], [2.25, 4.25, 8.25, 16.25]),
])
def test_api_retries_then_returns_answer(api_server, monkeypatch, retry_after, expected):
    waits = []
    remaining = iter(retry_after)

    def reply(body):
        try:
            value = next(remaining)
        except StopIteration:
            return 200, {}, _api_answer()
        return 429, {"Retry-After": value} if value is not None else {}, {"error": "rate limit"}

    _, requests = api_server(reply)
    monkeypatch.setattr(_chat_api.time, "time", lambda: 1000)
    monkeypatch.setattr(_chat_api.time, "sleep", waits.append)
    monkeypatch.setattr(_chat_api.random, "uniform", lambda low, high: 0.25)
    assert _chat_api._request(b"{}").get("answer") == _api_answer()["choices"][0]["message"]["content"]
    assert waits == expected and len(requests) == 5


@pytest.mark.parametrize("response, detail", [
    ({"error": {"message": "model not found\x1b\x00\u0085 local-test-key " + "x" * 900}},
     "model not found  " + "x" * 783),
    (b"reasoning_effort not supported\r\n local-test-key", "reasoning_effort not supported"),
    ({"error": {"code": "invalid_model"}}, '{"error": {"code": "invalid_model"}}'),
])
def test_api_reports_sanitized_http_error(api_server, monkeypatch, response, detail):
    monkeypatch.setenv("CASSANDRA_API_KEY", "local-test-key")
    api_server(lambda body: (400, {}, response))
    with pytest.raises(RuntimeError) as error:
        llm.complete("contract A {}", Answer)
    assert str(error.value) == f"The chat API returned HTTP 400. {detail}"


def test_api_uses_proxy_only_for_https(api_server, monkeypatch):
    proxy, tunnels = api_server(lambda body: (502, {}, b""))
    _, direct = api_server(lambda body: (200, {}, _api_answer()))
    proxy = proxy.removesuffix("/v1")
    monkeypatch.setenv("http_proxy", proxy)
    monkeypatch.setenv("https_proxy", proxy)
    monkeypatch.setenv("no_proxy", "")
    monkeypatch.setenv("CASSANDRA_API_KEY", "local-test-key")
    assert llm.complete("contract A {}", Answer)[0].bug_class == "reentrancy"
    assert len(direct) == 1 and tunnels == []

    monkeypatch.setenv("CASSANDRA_API_URL", "https://api.example.test/v1")
    with pytest.raises(RuntimeError, match="could not be reached: Tunnel connection failed: 502"):
        llm.complete("contract A {}", Answer)
    (target, headers, body), = tunnels
    assert target == "api.example.test:443"
    assert "Authorization" not in headers and body == {}


@pytest.mark.parametrize("status, reason", [(401, "did not accept the key"), (403, "did not accept the key"),
                                           (500, "returned HTTP 500")])
def test_api_error_never_shows_echoed_key(api_server, monkeypatch, capsys, status, reason):
    key = "local-test-key"
    monkeypatch.setenv("CASSANDRA_API_KEY", key)
    api_server(lambda body: (status, {}, {"error": f"Received Bearer {key}"}))
    with pytest.raises(RuntimeError, match=reason) as error:
        llm.complete("contract A {}", Answer)
    assert key not in str(error.value)
    assert all(key not in stream for stream in capsys.readouterr())


@pytest.mark.parametrize("response, reason", [
    (b"invalid JSON", "response is not JSON"),
    ({"choices": []}, "no choices"),
    ({"choices": [{"message": {"refusal": "declined"}}]}, "refused the request"),
    ({"choices": [{"finish_reason": "length"}]}, "cut short"),
    ({"choices": [{"finish_reason": "content_filter"}]}, "content filter"),
    (_api_answer("invalid JSON"), "answer is not JSON"),
    (_api_answer('{"bug_class": 123}'), "did not match the schema"),
])
def test_api_rejects_unusable_answers(api_server, response, reason):
    api_server(lambda body: (200, {}, response))
    with pytest.raises(RuntimeError, match=reason):
        llm.complete("contract A {}", Answer)


def test_api_refuses_non_local_http(monkeypatch):
    monkeypatch.setenv("CASSANDRA_API_URL", "http://example.test/v1")
    with pytest.raises(RuntimeError, match="HTTP only for localhost"):
        llm.complete("contract A {}", Answer)


def test_api_caps_response_size(api_server):
    api_server(lambda body: (200, {}, b" " * (10 * 1024 * 1024 + 1)))
    with pytest.raises(RuntimeError, match="answer exceeded 10 MB"):
        llm.complete("contract A {}", Answer)


@pytest.mark.parametrize("backoff, stop", [(False, True), (False, False), (True, True)])
def test_api_call_can_be_stopped_or_time_out(api_server, stop, backoff):
    started, release = Event(), Event()

    def slow_answer(body):
        started.set()
        if backoff:
            return 429, {"Retry-After": "60"}, {"error": "rate limit"}
        release.wait(10)
        return 200, {}, _api_answer()

    _, requests = api_server(slow_answer)
    cancel = llm.AuditCancellation()

    def run():
        token = llm.audit_cancellation.set(cancel)
        try:
            llm.complete("contract A {}", Answer, timeout=80 if stop else 3)
        finally:
            llm.audit_cancellation.reset(token)

    with ThreadPoolExecutor(1) as pool:
        call = pool.submit(run)
        try:
            assert started.wait(5)
            if stop:
                if backoff:
                    time.sleep(0.2)
                cancel.stop()
                with pytest.raises(llm.AuditStopped):
                    call.result(4)
            else:
                with pytest.raises(TimeoutError, match="LLM call exceeded"):
                    call.result(5)
        finally:
            release.set()
    assert len(requests) == 1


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
    instructions = next(a for a in args if a.startswith("model_instructions_file="))
    assert "smart contract auditor" in Path(json.loads(instructions.partition("=")[2])).read_text(encoding="utf-8")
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
                    llm.complete("stop", Answer, timeout=30)
        finally:
            llm.audit_cancellation.reset(token)

    child_handle = None
    with ThreadPoolExecutor(1) as pool:
        call = pool.submit(run)
        try:
            for _ in range(500):  # a busy computer starts programs slowly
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
        prompt, _, rest = prompt.partition("\n")
        assert '"bug_class"' in rest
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
    with pytest.raises(RuntimeError, match="too long for agy"):
        llm.complete("x" * llm.AGY_LIMIT, Answer)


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


def test_a_prompt_too_long_for_gemini_moves_to_the_next_model(monkeypatch):
    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-x,gpt-x")
    monkeypatch.setattr(llm, "_spent", {})
    monkeypatch.setattr(llm.shutil, "which", lambda name: name)
    monkeypatch.setattr(llm, "_codex", lambda *args: ('{"bug_class": "ok"}', llm.Usage()))
    assert llm.complete("x" * llm.AGY_LIMIT, Answer)[1].model == "gpt-x"
    assert not llm._spent  # a shorter prompt still goes to Gemini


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
