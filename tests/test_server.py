import threading
import time

import pytest
from starlette.testclient import TestClient

from cassandra_audit import claims, server
from cassandra_audit.claims import Claim
from cassandra_audit.llm import Usage
from cassandra_audit.schema import Report

GOOD = {"filename": "A.sol", "source": "contract A {}"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(server, "_job", {})
    monkeypatch.setattr(server, "audit", lambda path, root: Report(target=str(path), seconds=1))
    return TestClient(server.app, base_url="http://127.0.0.1:8765",
                      headers={"origin": "http://127.0.0.1:8765"})


def finish(client, key, kind="audits"):
    for _ in range(100):
        state = client.get(f"/api/{kind}/{key}").json()
        if state["status"] != "running":
            return state
        time.sleep(0.02)
    raise AssertionError("audit never finished")


def test_audit_round_trip_hides_local_paths(client):
    r = client.post("/api/audits", json=GOOD)
    assert r.status_code == 202
    result = finish(client, r.json()["id"])["result"]
    assert result["source"] == GOOD["source"] and result["report"]["target"] == "A.sol"


def test_crash_is_reported(client, monkeypatch):
    def boom(path, root):
        raise RuntimeError("model down")

    monkeypatch.setattr(server, "audit", boom)
    state = finish(client, client.post("/api/audits", json=GOOD).json()["id"])
    assert state["status"] == "error" and "model down" in state["error"]


def test_only_one_audit_at_a_time(client, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(server, "audit", lambda path, root: gate.wait(5) and Report(target="x"))
    key = client.post("/api/audits", json=GOOD).json()["id"]
    assert client.post("/api/audits", json=GOOD).status_code == 409
    gate.set()
    assert finish(client, key)["status"] == "done"


@pytest.mark.parametrize("headers", [{"origin": "https://evil.example"}, {"origin": "null"}])
def test_other_sites_cannot_start_an_audit(client, headers):
    assert client.post("/api/audits", json=GOOD, headers=headers).status_code == 403
    assert server._job == {}


def test_page_is_told_who_receives_the_file(client, monkeypatch):
    monkeypatch.setenv("CASSANDRA_MODEL", "gemini-x,gpt-x,gpt-y,claude-x")
    assert client.get("/api/config").json() == {"live": True, "sent_to": ["Google", "OpenAI", "Anthropic"]}


def test_a_file_in_a_project_is_audited_in_place(client, monkeypatch, tmp_path):
    file = tmp_path / "src" / "A.sol"
    file.parent.mkdir()
    file.write_text(GOOD["source"], encoding="utf-8")
    seen = []
    monkeypatch.setattr(server, "audit", lambda path: seen.append(path) or Report(target=str(path)))
    r = client.post("/api/file-audits", json={"path": f'"{file}"'})
    result = finish(client, r.json()["id"])["result"]
    assert seen == [file] and result["source"] == GOOD["source"] and result["report"]["target"] == "A.sol"


@pytest.mark.parametrize("path", ["A.sol", "../A.sol", "", 1, "//host/share/A.sol", "\\\\host\\share\\A.sol", "/\\host/share/A.sol", __file__, f"{__file__}.sol"])
def test_only_a_full_path_to_a_contract_is_accepted(client, path):
    assert client.post("/api/file-audits", json={"path": path}).status_code == 400
    assert client.post("/api/file-audits", json={"path": path}, headers={"origin": "https://evil.example"}).status_code == 403
    assert server._job == {}


def test_rebound_host_is_refused(client):
    assert client.get("/api/config", headers={"host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("body, code", [
    ({"filename": "../A.sol", "source": "x"}, 400), ({"filename": "A.sol", "source": " "}, 400),
    ({"filename": "A.sol"}, 400), ([1], 400), ({"filename": "A.sol", "source": "x" * 200_001}, 413)])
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


@pytest.mark.parametrize("first, second", [("audits", "claims"), ("claims", "audits")])
def test_an_audit_and_a_claim_check_do_not_overlap(checker, monkeypatch, first, second):
    gate = threading.Event()
    monkeypatch.setattr(server, "audit", lambda path, root: gate.wait(5) and Report(target="x"))
    monkeypatch.setattr(server, "check", lambda *a: gate.wait(5) and claims.Result(functions={}, rows=[]))
    bodies = {"audits": GOOD, "claims": CHECK}
    key = checker.post(f"/api/{first}", json=bodies[first]).json()["id"]
    assert checker.post(f"/api/{second}", json=bodies[second]).status_code == 409
    gate.set()
    assert finish(checker, key, first)["status"] == "done"


@pytest.mark.parametrize("change, headers, code", [
    ({}, {"origin": "https://evil.example"}, 403), ({}, {"content-type": "text/plain"}, 415),
    ({"report": " "}, {}, 400), ({"report": 1}, {}, 400), ({"contract": "contract A {}"}, {}, 400),
    ({"contract": None}, {}, 400), ({"report": "x" * 200_001}, {}, 413)])
def test_bad_claim_checks_are_refused(checker, change, headers, code):
    r = checker.post("/api/claims", json=CHECK | change, headers=headers)
    assert r.status_code == code and r.json()["error"] and server._job == {}
