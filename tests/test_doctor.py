from types import SimpleNamespace

import pytest

from cassandra_audit import doctor


@pytest.mark.parametrize("model, installed, code, ok, text", [
    ("gpt-6.2-sol", "codex", 0, True, "through codex"),
    ("gpt-6.2-sol", "codex", 1, False, "codex login"),
    ("gpt-6.2-sol", None, 0, False, "needs the codex CLI"),
    ("gemini-4-hydrogen-medium", "agy", 1, True, "through agy"),
    ("claude-sonnet-5-6", "claude", 1, False, "claude auth login"),
    ("gemini-4-hydrogen-medium,gpt-6.2-sol", "any", 1, False, "codex login"),
])
def test_model_check(monkeypatch, model, installed, code, ok, text):
    monkeypatch.delenv("CASSANDRA_API_URL", raising=False)
    monkeypatch.setenv("CASSANDRA_MODEL", model)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: installed)
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=code))
    result = doctor._model()
    assert result[0] is ok and text in result[1]


@pytest.mark.parametrize("key, status", [("local-test-key", "key not checked"), ("", "no key is set")])
def test_api_model_check_is_offline(monkeypatch, key, status):
    monkeypatch.setenv("CASSANDRA_MODEL", "gpt-test,gemini-test")
    monkeypatch.setenv("CASSANDRA_API_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("CASSANDRA_API_KEY", key)
    monkeypatch.setattr(doctor, "_on_path", lambda _: pytest.fail("API mode must not look for a CLI"))
    assert doctor._model() == (True, f"gpt-test through 127.0.0.1 ({status}); gemini-test through 127.0.0.1 ({status})")


@pytest.mark.parametrize("url, reason", [
    ("http://example.test/v1", "can use HTTP only for localhost"),
    ("https://user:local-test-key@example.test/v1", "cannot contain user info"),
    ("https://example.test/v1?", "cannot contain a query or fragment"),
    ("https://example.test/v1#", "cannot contain a query or fragment"),
    ("ftp://example.test/v1", "must use HTTPS or local HTTP"),
    ("https://example.test:wrong/v1", "must be a valid URL"),
    ("https:///v1", "must have a valid host and port"),
])
def test_bad_api_url_is_missing(monkeypatch, capsys, url, reason):
    monkeypatch.setenv("CASSANDRA_MODEL", "gpt-test")
    monkeypatch.setenv("CASSANDRA_API_URL", url)
    monkeypatch.setattr(doctor.importlib.util, "find_spec", lambda name: object())
    for name in ("_compiler", "_slither", "_past_bugs"):
        monkeypatch.setattr(doctor, name, lambda: (True, "fine"))
    assert doctor.problems() == 1
    out = capsys.readouterr().out
    assert f"MISSING  CASSANDRA_API_URL {reason}" in out
    assert "local-test-key" not in out


def test_every_missing_part_is_counted_and_says_what_to_run(monkeypatch, capsys):
    monkeypatch.setattr(doctor.importlib.util, "find_spec", lambda name: object())
    for name in ("_model", "_slither", "_past_bugs"):
        monkeypatch.setattr(doctor, name, lambda: (True, "fine"))
    monkeypatch.setattr(doctor, "_compiler", lambda: (False, "run this"))
    assert doctor.problems() == 1
    assert "MISSING  run this" in capsys.readouterr().out
