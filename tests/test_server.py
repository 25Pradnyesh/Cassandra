import threading
import time

import pytest
from starlette.testclient import TestClient

from cassandra_audit import server
from cassandra_audit.schema import Report

GOOD = {"filename": "A.sol", "source": "contract A {}"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(server, "_job", {})
    monkeypatch.setattr(server, "audit", lambda path: Report(target=str(path), seconds=1))
    return TestClient(server.app, base_url="http://127.0.0.1:8765",
                      headers={"origin": "http://127.0.0.1:8765"})


def finish(client, key):
    for _ in range(100):
        state = client.get(f"/api/audits/{key}").json()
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
    def boom(path):
        raise RuntimeError("model down")

    monkeypatch.setattr(server, "audit", boom)
    state = finish(client, client.post("/api/audits", json=GOOD).json()["id"])
    assert state["status"] == "error" and "model down" in state["error"]


def test_only_one_audit_at_a_time(client, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(server, "audit", lambda path: gate.wait(5) and Report(target="x"))
    key = client.post("/api/audits", json=GOOD).json()["id"]
    assert client.post("/api/audits", json=GOOD).status_code == 409
    gate.set()
    assert finish(client, key)["status"] == "done"


@pytest.mark.parametrize("headers", [{"origin": "https://evil.example"}, {"origin": "null"}])
def test_other_sites_cannot_start_an_audit(client, headers):
    assert client.post("/api/audits", json=GOOD, headers=headers).status_code == 403
    assert server._job == {}


def test_rebound_host_is_refused(client):
    assert client.get("/api/config", headers={"host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("body, code", [
    ({"filename": "../A.sol", "source": "x"}, 400), ({"filename": "A.sol", "source": " "}, 400),
    ({"filename": "A.sol"}, 400), ([1], 400), ({"filename": "A.sol", "source": "x" * 200_001}, 413)])
def test_bad_input(client, body, code):
    assert client.post("/api/audits", json=body).status_code == code
