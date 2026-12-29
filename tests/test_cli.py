import os
import subprocess
import sys
from io import BytesIO
from types import SimpleNamespace

import pytest

from cassandra_audit import cli, doctor, setup
from cassandra_audit.agents import __main__ as agents
from cassandra_audit.mcp_server import tools
from cassandra_audit.rag import corpus, retrieval
from scripts import fetch_rag


@pytest.mark.parametrize("command, module, args", [
    ("audit", "agents.__main__", ["contract.sol", "--break", "access_control=9", "--json"]),
    ("check", "claims", ["report.md", "contract.sol", "--json"]),
    ("serve", "server", []),
    ("doctor", "doctor", []),
    ("setup", "setup", []),
])
def test_dispatch(monkeypatch, command, module, args):
    def load(name):
        assert name == f"cassandra_audit.{module}"

        def main(*positional, **kwargs):
            if args:
                assert positional == (args,)
                assert kwargs == {"prog": f"cassandra {command}"}
            else:
                assert positional == () and kwargs == {}
            return 7

        return SimpleNamespace(main=main)

    monkeypatch.setattr(cli, "import_module", load)
    monkeypatch.setattr(sys, "argv", ["cassandra", command, *args])
    assert cli.main() == 7


@pytest.mark.parametrize("error, status", [("", 0), ("stub failure", 1)])
def test_audit_options_and_status(monkeypatch, tmp_path, capsys, error, status):
    contract = tmp_path / "contract.sol"
    contract.touch()

    def audit(path, chaos):
        assert path == contract
        assert chaos == {"access_control": 9}
        return SimpleNamespace(error=error, model_dump_json=lambda *, indent: '{"stub": true}')

    monkeypatch.setattr(agents, "audit", audit)
    assert cli.main(["audit", "--json", str(contract), "--break", "access_control=9"]) == status
    assert capsys.readouterr().out == '{"stub": true}\n'


@pytest.fixture
def checkout(monkeypatch, tmp_path):
    repo = tmp_path / "clone"
    outside = tmp_path / "other"
    web = repo / "web"
    cache = repo / "rag-cache"
    outside.mkdir()
    web.mkdir(parents=True)
    monkeypatch.chdir(outside)
    monkeypatch.setattr(setup, "REPO", repo)
    monkeypatch.setattr(corpus, "CACHE", cache)
    calls = []
    monkeypatch.setattr(tools, "_compiler", lambda specs, scratch: None)

    def install(specs, scratch):
        calls.append(("solc", specs))
        return scratch / "solc"

    monkeypatch.setattr(tools, "_download_compiler", install)
    monkeypatch.setattr(doctor, "main", lambda: calls.append("doctor") or 0)
    bin_dir = tmp_path / "bin"
    monkeypatch.setenv("PATH", os.pathsep.join((".", str(bin_dir))))
    monkeypatch.setattr(doctor.shutil, "which", lambda path: path)
    return SimpleNamespace(repo=repo, outside=outside, web=web, cache=cache, bin=bin_dir, calls=calls)


def test_setup_from_another_folder_continues_after_failure(checkout, monkeypatch, capsys):
    node = "node.exe" if os.name == "nt" else "node"
    npm = "npm.cmd" if os.name == "nt" else "npm"
    (checkout.outside / node).touch()

    def run(args, *, cwd, check, **kwargs):
        assert check is True
        checkout.calls.append((args, cwd))
        if args[0] == sys.executable:
            raise subprocess.CalledProcessError(3, args)
        return SimpleNamespace(stdout="v22.12.0\n")

    monkeypatch.setattr(setup.subprocess, "run", run)
    assert cli.main(["setup"]) == 1
    assert checkout.calls == [
        ("solc", ["0.8.28"]),
        ([sys.executable, "-I", str(checkout.repo / "scripts" / "fetch_rag.py")], checkout.repo),
        ([str(checkout.bin / node), "--version"], checkout.repo),
        ([str(checkout.bin / npm), "ci"], checkout.web),
        ([str(checkout.bin / npm), "run", "build"], checkout.web),
        "doctor",
    ]
    out = capsys.readouterr().out
    assert "Failed to prepare the search index" in out
    assert "Audits can still run without similar past findings." in out


def test_setup_skips_finished_work_and_returns_doctor_status(checkout, monkeypatch):
    index = retrieval.index_path(checkout.cache)
    index.mkdir(parents=True)
    (index / "chunks.json").touch()
    assert not doctor._past_bugs()[0]  # the database is missing
    database = index / "qdrant/collection/chunks/storage.sqlite"
    database.parent.mkdir(parents=True)
    database.touch()
    assert not doctor._past_bugs()[0]  # and so is its description
    (index / "qdrant/meta.json").touch()
    dist = checkout.web / "dist"
    dist.mkdir()
    (dist / "index.html").touch()
    monkeypatch.setattr(tools, "_compiler", lambda specs, scratch: scratch / "solc")
    monkeypatch.setattr(setup.subprocess, "run", lambda *a, **k: pytest.fail("ran a finished step"))
    monkeypatch.setattr(doctor, "main", lambda: checkout.calls.append("doctor") or 1)
    assert setup.main() == 1
    assert checkout.calls == ["doctor"]


def test_setup_rebuilds_the_page_after_an_update(checkout, monkeypatch):
    (checkout.web / "dist").mkdir()
    built = checkout.web / "dist" / "index.html"
    built.touch()
    os.utime(built, (1, 1))
    (checkout.web / "src").mkdir()
    (checkout.web / "src" / "App.tsx").touch()
    monkeypatch.setattr(setup.subprocess, "run", lambda args, **k: checkout.calls.append(args[1:]) or SimpleNamespace(stdout="v24.0.0"))
    setup._page()
    assert checkout.calls[-1] == ["run", "build"]


@pytest.mark.parametrize("version", [None, "v22.11.9", "v20.19.0"])
def test_setup_with_missing_or_old_node(checkout, monkeypatch, capsys, version):
    def run(args, **kwargs):
        assert args[-1] in ("--version", str(checkout.repo / "scripts" / "fetch_rag.py"))
        return SimpleNamespace(stdout=version)

    if version is None:
        monkeypatch.setattr(doctor.shutil, "which", lambda path: None)
    monkeypatch.setattr(setup.subprocess, "run", run)
    assert setup.main() == 0
    assert checkout.calls[-1] == "doctor"
    assert "Optional web page skipped." in capsys.readouterr().out


def test_a_cut_off_download_is_not_kept(tmp_path, monkeypatch):
    class Response(BytesIO):
        headers = {"Content-Length": "1000"}

    monkeypatch.setattr(fetch_rag, "urlopen", lambda *a, **k: Response(b"short"))
    with pytest.raises(OSError, match="cut off"):
        fetch_rag.download("https://example.test/a.pdf", tmp_path / "a.pdf")
    assert list(tmp_path.iterdir()) == []


def test_setup_without_the_web_page(checkout, monkeypatch):
    monkeypatch.setenv("CASSANDRA_NO_PAGE", "1")
    monkeypatch.setattr(setup.subprocess, "run", lambda *a, **k: pytest.fail("built the page"))
    setup._page()
