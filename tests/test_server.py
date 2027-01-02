import threading
import time

import pytest
from starlette.testclient import TestClient

from cassandra_audit import claims, server
from cassandra_audit.claims import Claim
from cassandra_audit.llm import Usage
from cassandra_audit.schema import Coverage, Report

GOOD = {"filename": "A.sol", "source": "contract A {}"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "_pending", {})
    monkeypatch.setattr(server, "_finished", {})
    monkeypatch.setattr(server, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(server, "audit", lambda path, **kw: Report(target=str(path), seconds=1))
    return TestClient(server.app, base_url="http://127.0.0.1:8765",
                      headers={"origin": "http://127.0.0.1:8765"})


def finish(client, key, kind="audits"):
    for _ in range(100):
        state = client.get(f"/api/{kind}/{key}").json()
        if state["status"] not in ("waiting", "running", "stopping"):
            return state
        time.sleep(0.02)
    raise AssertionError("audit never finished")


def test_audit_round_trip_hides_local_paths(client):
    r = client.post("/api/audits", json=GOOD)
    assert r.status_code == 202
    result = finish(client, r.json()["id"])["result"]
    assert result["source"] == GOOD["source"] and result["report"]["target"] == "A.sol"


def test_upload_limit_uses_decoded_utf8_bytes(client):
    source = GOOD["source"].ljust(1_000_000, "\n")
    response = client.post("/api/audits", json=GOOD | {"source": source})
    assert response.status_code == 202
    assert finish(client, response.json()["id"])["result"]["source"] == source
    rejected = client.post("/api/audits", json=GOOD | {"source": "\u00e9" * 500_001})
    assert rejected.status_code == 413 and "1000 kB" in rejected.json()["error"]


def test_finished_report_is_saved_even_with_a_report_error(client, monkeypatch):
    monkeypatch.setattr(server, "audit", lambda path, **kw: Report(
        target=str(path), error="some checks failed", coverage=[Coverage(surface="other", checked=True)]))
    key = client.post("/api/audits", json=GOOD).json()["id"]
    state = finish(client, key)
    assert state["status"] == "done" and state["result"]["report"]["error"]
    assert [path.name for path in server.REPORTS.iterdir()] == [key]
    entry, = client.get("/api/reports").json()
    assert entry == {"id": key, "filename": "A.sol", "time": entry["time"],
                     "findings": 0, "coverage_checked": 1, "coverage_total": 1}
    assert entry["time"]
    monkeypatch.setattr(server, "_finished", {})
    assert client.get(f"/api/audits/{key}").status_code == 404
    assert client.get(f"/api/reports/{key}").json() == state["result"]


def test_only_the_newest_twenty_reports_are_kept(client):
    keys = []
    for _ in range(21):
        key = client.post("/api/audits", json=GOOD).json()["id"]
        assert finish(client, key)["status"] == "done"
        keys.append(key)
    assert [entry["id"] for entry in client.get("/api/reports").json()] == list(reversed(keys[1:]))
    assert {path.name for path in server.REPORTS.iterdir()} == set(keys[1:])
    assert client.get(f"/api/reports/{keys[0]}").status_code == 404


@pytest.mark.parametrize("key", ["x", "A" * 32, "a" * 33, "a" * 32 + ".tmp"])
def test_bad_report_id(client, key):
    assert client.get(f"/api/reports/{key}").status_code == 404
    assert client.delete(f"/api/reports/{key}").status_code == 404


def test_only_the_local_page_can_delete_a_report(client):
    key = client.post("/api/audits", json=GOOD).json()["id"]
    finish(client, key)
    url = f"/api/reports/{key}"
    assert client.delete(url, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.delete(url).status_code == 200
    assert client.get(url).status_code == 404
    assert client.get("/api/reports").json() == []


def test_missing_delete_origin_is_refused(client):
    client.headers.pop("origin")
    assert client.delete(f"/api/reports/{'a' * 32}").status_code == 403


def test_corrupt_and_foreign_reports_are_left_alone(client):
    key = client.post("/api/audits", json=GOOD).json()["id"]
    finish(client, key)
    saved = (server.REPORTS / key).read_text(encoding="utf-8")
    files = {"a" * 32: "{", "b" * 32: saved, "c" * 32: '{"report": {}}', key + ".tmp": saved}
    for name, content in files.items():
        (server.REPORTS / name).write_text(content, encoding="utf-8")
        assert client.get(f"/api/reports/{name}").status_code == 404
        assert client.delete(f"/api/reports/{name}").status_code == 404
    assert [entry["id"] for entry in client.get("/api/reports").json()] == [key]
    assert {path.name for path in server.REPORTS.iterdir()} == {key, *files}


def test_save_failure_does_not_fail_the_audit(client):
    server.REPORTS.touch()
    key = client.post("/api/audits", json=GOOD).json()["id"]
    assert finish(client, key)["status"] == "done"
    assert client.get("/api/reports").json() == []


def test_crash_is_reported(client, monkeypatch):
    def boom(path, **kw):
        raise RuntimeError("model down")

    monkeypatch.setattr(server, "audit", boom)
    state = finish(client, client.post("/api/audits", json=GOOD).json()["id"])
    assert state["status"] == "error" and "model down" in state["error"]
    assert client.get("/api/reports").json() == []


def test_audits_wait_in_order_and_can_be_stopped(client, monkeypatch):
    gate = threading.Event()
    seen = []

    def work(path, **kw):
        seen.append(path.name)
        assert gate.wait(5)
        return Report(target=str(path))

    monkeypatch.setattr(server, "audit", work)
    paths = []
    try:
        for i in range(6):
            response = client.post("/api/audits", json=GOOD | {"filename": f"A{i}.sol"})
            assert response.status_code == 202
            paths.append(f"/api/audits/{response.json()['id']}")
        state = client.get(paths[5]).json()
        assert state["status"] == "waiting" and state["ahead"] == 5
        assert client.post("/api/audits", json=GOOD).status_code == 409
        assert client.delete(paths[1]).json() == {"status": "stopped"}
        assert client.get(paths[5]).json()["ahead"] == 4
    finally:
        gate.set()
    assert finish(client, paths[5].split("/")[-1])["status"] == "done"
    assert client.get(paths[0]).json()["result"]["filename"] == "A0.sol"
    assert client.get(paths[1]).json()["status"] == "stopped"
    assert seen == ["A0.sol", "A2.sol", "A3.sol", "A4.sol", "A5.sol"]


def test_stop_audit_waits_for_cleanup_and_does_not_save(client, monkeypatch):
    entered, cleanup = threading.Event(), threading.Event()

    def work(path, *, on_step, cancel, **kw):
        on_step("static")
        on_step("planner")
        on_step("accounting")
        entered.set()
        cleanup.wait(5)
        assert cancel.stopped.is_set()
        return Report(target=str(path))

    with monkeypatch.context() as patch:
        patch.setattr(server, "audit", work)
        key = client.post("/api/audits", json=GOOD).json()["id"]
        url = f"/api/audits/{key}"
        try:
            assert entered.wait(5)
            state = client.get(url).json()
            assert state["finished_steps"] == ["static", "planner", "accounting"]
            assert state["total_steps"] == 10
            assert client.delete(url, headers={"origin": "https://other.example"}).status_code == 403
            assert client.get(url).json()["status"] == "running"
            for _ in range(2):
                response = client.delete(url)
                assert response.status_code == 202 and response.json() == {"status": "stopping"}
            assert client.get(url).json()["status"] == "stopping"
            queued = client.post("/api/audits", json=GOOD)
            queued_url = f"/api/audits/{queued.json()['id']}"
            assert client.get(queued_url).json()["status"] == "waiting"
            assert client.delete(queued_url).status_code == 200
        finally:
            cleanup.set()
        state = finish(client, key)
        assert state["status"] == "stopped" and state["result"] is None
        assert client.delete(url).status_code == 200
        assert client.delete("/api/audits/unknown").status_code == 404
        assert client.get("/api/reports").json() == []
    next_key = client.post("/api/audits", json=GOOD).json()["id"]
    assert finish(client, next_key)["status"] == "done"
    assert client.delete(f"/api/audits/{next_key}").json() == {"error": "the audit has already ended"}


@pytest.mark.parametrize("headers", [{"origin": "https://evil.example"}, {"origin": "null"}])
def test_other_sites_cannot_start_an_audit(client, headers):
    assert client.post("/api/audits", json=GOOD, headers=headers).status_code == 403
    assert server._pending == {}


def test_page_is_told_who_receives_the_file(client, monkeypatch):
    monkeypatch.delenv("CASSANDRA_API_URL", raising=False)
    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-x,gpt-x,gpt-y,claude-x")
    assert client.get("/api/config").json() == {"live": True, "sent_to": ["Google", "OpenAI", "Anthropic"]}
    monkeypatch.setenv("CASSANDRA_API_URL", "https://api.example.test/v1")
    assert client.get("/api/config").json() == {"live": True, "sent_to": ["api.example.test"]}
    monkeypatch.setenv("CASSANDRA_API_URL", "http://api.example.test/v1")
    assert client.get("/api/config").json() == {"live": False, "sent_to": []}


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_a_file_in_a_project_is_audited_in_place(client, monkeypatch, tmp_path, encoding):
    file = tmp_path / "src" / "A.sol"
    file.parent.mkdir()
    file.write_text(GOOD["source"], encoding=encoding)
    seen = []
    monkeypatch.setattr(server, "audit", lambda path, **kw: seen.append(path) or Report(target=str(path)))
    r = client.post("/api/file-audits", json={"path": f'"{file}"'})
    result = finish(client, r.json()["id"])["result"]
    assert seen == [file] and result["source"] == GOOD["source"] and result["report"]["target"] == "A.sol"
    assert client.get(f"/api/reports/{r.json()['id']}").json() == result


@pytest.mark.parametrize("path", ["A.sol", "../A.sol", "", 1, "//host/share/A.sol", "\\\\host\\share\\A.sol", "/\\host/share/A.sol", __file__, f"{__file__}.sol"])
def test_only_a_full_path_to_a_contract_is_accepted(client, path):
    assert client.post("/api/file-audits", json={"path": path}).status_code == 400
    assert client.post("/api/file-audits", json={"path": path}, headers={"origin": "https://evil.example"}).status_code == 403
    assert server._pending == {}


def test_rebound_host_is_refused(client):
    assert client.get("/api/config", headers={"host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("body, code", [
    ({"filename": "../A.sol", "source": "x"}, 400), ({"filename": "A.sol", "source": " "}, 400),
    ({"filename": "A.sol"}, 400), ([1], 400), ({"filename": "A.sol", "source": "x" * 1_000_001}, 413)])
def test_bad_input(client, body, code):
    assert client.post("/api/audits", json=body).status_code == code


CHECK = {"report": "f was checked: x = 12345;", "contract": "contract A { function f() public { x = 12345; } }"}


@pytest.fixture
def checker(client, monkeypatch):
    found = Claim(said="f was checked", kind="safe", functions=["f"], bug_classes=[], quotes=["x = 12345;"], lines=[])
    monkeypatch.setattr(claims, "extract", lambda report: ([found], Usage(input_tokens=5)))
    return client


def test_claim_check_round_trip(checker):
    r = checker.post("/api/claims", json=CHECK)
    assert r.status_code == 202
    key = r.json()["id"]
    result = finish(checker, key, "claims")["result"]
    assert result["functions"] == {"A.f": "quote verified"} and result["rows"][0]["matched_lines"] == [1]
    assert checker.get(f"/api/audits/{key}").status_code == 404  # an audit page must not read it as a report
    response = checker.delete(f"/api/audits/{key}")
    assert response.status_code == 409 and response.json() == {"error": "claim checks cannot be stopped"}
    assert checker.get("/api/reports").json() == []


def test_claim_check_accepts_two_full_files(checker):
    padding = "\n" * 199_000  # each doubles in JSON
    body = {"report": CHECK["report"] + padding, "contract": CHECK["contract"] + padding}
    response = checker.post("/api/claims", json=body)
    assert response.status_code == 202
    finish(checker, response.json()["id"], "claims")


@pytest.mark.parametrize("first, second", [("audits", "claims"), ("claims", "audits")])
def test_an_audit_and_a_claim_check_do_not_overlap(checker, monkeypatch, first, second):
    gate = threading.Event()
    monkeypatch.setattr(server, "audit", lambda path, **kw: gate.wait(5) and Report(target="x"))
    monkeypatch.setattr(server, "check", lambda *a: gate.wait(5) and claims.Result(functions={}, rows=[]))
    bodies = {"audits": GOOD, "claims": CHECK}
    key = checker.post(f"/api/{first}", json=bodies[first]).json()["id"]
    try:
        queued = checker.post(f"/api/{second}", json=bodies[second])
        assert queued.status_code == 202
        next_key = queued.json()["id"]
        assert checker.get(f"/api/{second}/{next_key}").json()["status"] == "waiting"
    finally:
        gate.set()
    assert finish(checker, key, first)["status"] == "done"
    assert finish(checker, next_key, second)["status"] == "done"


@pytest.mark.parametrize("change, headers, code", [
    ({}, {"origin": "https://evil.example"}, 403), ({}, {"content-type": "text/plain"}, 415),
    ({"report": " "}, {}, 400), ({"report": 1}, {}, 400), ({"contract": "contract A {}"}, {}, 400),
    ({"contract": None}, {}, 400), ({"report": "x" * 1_000_001}, {}, 413)])
def test_bad_claim_checks_are_refused(checker, change, headers, code):
    r = checker.post("/api/claims", json=CHECK | change, headers=headers)
    assert r.status_code == code and r.json()["error"] and server._pending == {}
