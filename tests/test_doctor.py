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
    monkeypatch.setenv("CASSANDRA_MODEL", model)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: installed)
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=code))
    result = doctor._model()
    assert result[0] is ok and text in result[1]


def test_every_missing_part_is_counted_and_says_what_to_run(monkeypatch, capsys):
    monkeypatch.setattr(doctor.importlib.util, "find_spec", lambda name: object())
    for name in ("_model", "_slither", "_past_bugs"):
        monkeypatch.setattr(doctor, name, lambda: (True, "fine"))
    monkeypatch.setattr(doctor, "_compiler", lambda: (False, "run this"))
    assert doctor.problems() == 1
    assert "MISSING  run this" in capsys.readouterr().out
