import json
import os
import subprocess
import sys
from io import BytesIO
from types import SimpleNamespace

import pytest

from cassandra_audit import cli, doctor, llm, project, setup
from cassandra_audit.agents import __main__ as agents
from cassandra_audit.agents import cross
from cassandra_audit.llm import Usage
from cassandra_audit.mcp_server import tools
from cassandra_audit.rag import corpus, retrieval
from cassandra_audit.schema import Coverage, Report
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
    assert cli.main(["audit", "--json", str(contract), "--break", "access_control=9", "--yes"]) == status
    assert capsys.readouterr().out == '{"stub": true}\n'


def test_audit_folder_previews_without_a_model(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(project, "MAX_BYTES", 100)
    monkeypatch.setattr(agents, "audit", lambda *args: pytest.fail("preview called audit"))
    monkeypatch.setattr(cross, "complete", lambda *args: pytest.fail("preview called cross review"))
    folder = tmp_path / "lib"
    for name, source in {
        "src/Z.sol": "contract Z { function f() public {} }",
        "A.sol": "contract A { function f() public {} }",
        "src/lib/Own.sol": "contract O { function f() public {} }",
        "lib/Dependency.sol": "contract C { function f() public {} }",
        ".hidden/Hidden.sol": "",
        "out/Build.sol": "",
        "test/Test.sol": "",
        "scripts/Script.sol": "",
        "mocks/Mock.sol": "",
        "A.t.sol": "",
        "A.s.sol": "",
        "Large.sol": " " * 101,
        "I.sol": "interface I { function f() external; }",
    }.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    sarif = tmp_path / "preview.sarif"

    assert cli.main(["audit", str(folder), "--json", "--sarif", str(sarif)]) == 0
    out = capsys.readouterr().out
    assert out.splitlines() == [
        "3 contract files to audit, about 105,000 input tokens:", "  A.sol", "  src/Z.sol", "  src/lib/Own.sol",
        "Left out: 1 build folders", "Left out: 1 dependency folders", "Left out: 1 files that are too large",
        "Left out: 1 files without function bodies", "Left out: 1 hidden folders", "Left out: 2 test and script files",
        "Left out: 3 test, script and mock folders", "Contracts together: linked files are reviewed in batches, with a judge if findings are reported.",
        "Nothing was audited yet. Add --yes to start."]
    assert not sarif.exists()


def test_a_folder_without_contracts_is_an_error(tmp_path):
    with pytest.raises(SystemExit):
        cli.main(["audit", str(tmp_path), "--yes"])


@pytest.mark.parametrize("as_json", [False, True])
def test_audit_folder_keeps_reports_after_a_failure(tmp_path, monkeypatch, capsys, as_json):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "test"
    folder.mkdir()
    for name in ("C", "B", "A"):
        (folder / f"{name}.sol").write_text("contract C { function f() public {} }", encoding="utf-8")
    calls = []

    def audit(path, chaos):
        calls.append(path.name)
        assert chaos == {"access_control": 2}
        if path.name == "B.sol":
            raise RuntimeError("worker failed")
        return Report(target=path.name, coverage=[Coverage(surface="calls", checked=path.name == "C.sol")])

    monkeypatch.setattr(agents, "audit", audit)
    monkeypatch.setattr(cross, "complete", lambda prompt, output: (output(findings=[], pairs=[]), Usage()))
    args = ["audit", "test", "--yes", "--break", "access_control=2"]
    if as_json:
        args += ["--json", "--sarif", "report.sarif"]
    assert cli.main(args) == 1
    out, err = capsys.readouterr()
    assert calls == ["A.sol", "B.sol", "C.sol"]
    assert err.splitlines() == ["1 of 3: A.sol", "2 of 3: B.sol", "B.sol: RuntimeError: worker failed", "3 of 3: C.sol"]
    if as_json:
        reports = json.loads(out)
        assert [report["target"].replace("\\", "/") for report in reports] == ["A.sol", "test/B.sol", "C.sol", "test"]
        assert reports[1]["error"] == "RuntimeError: worker failed"
        runs = json.loads((tmp_path / "report.sarif").read_text(encoding="utf-8"))["runs"]
        assert len(runs) == 1
        invocation = runs[0]["invocations"][0]
        assert not invocation["executionSuccessful"]
        assert [n["message"]["text"].split(":")[0] for n in invocation["toolExecutionNotifications"]] == [
            "test/A.sol", "test/B.sol", "test",
        ]
    else:
        assert "A.sol: 0 findings, 0 notes" in out and "C.sol: 0 findings, 0 notes" in out
        assert "Contracts together" in out
        assert out.splitlines()[-3:] == ["  A.sol: 0 findings, some parts not checked",
                                         "  B.sol: FAILED, 0 findings, some parts not checked", "  C.sol: 0 findings"]


def test_audit_folder_stops_when_all_models_reach_their_limit(tmp_path, monkeypatch, capsys):
    for name in ("A.sol", "B.sol", "C.sol", "D.sol"):
        (tmp_path / name).write_text("contract C { function f() public {} }", encoding="utf-8")
    calls, models = [], []

    def provider(prompt, schema, model, timeout, tmp):
        models.append(model)
        raise RuntimeError("You've hit your usage limit.")

    def audit(path, chaos):
        calls.append(path.name)
        if path.name == "A.sol":
            return Report(target=str(path), input_tokens=31)
        try:
            llm.complete("audit", Report)
        except RuntimeError as exc:
            return Report(target=str(path), error=str(exc))

    monkeypatch.setenv("CASSANDRA_MODEL", "gpt-first,gpt-last")
    monkeypatch.delenv("CASSANDRA_API_URL", raising=False)
    monkeypatch.setattr(llm, "_spent", {})
    monkeypatch.setattr(llm, "_codex", provider)
    monkeypatch.setattr(agents, "audit", audit)
    monkeypatch.setattr(agents, "review", lambda *args: pytest.fail("cross review ran after the limit"))
    sarif = tmp_path / "report.sarif"
    assert cli.main(["audit", str(tmp_path), "--yes", "--json", "--sarif", str(sarif)]) == 1
    out, err = capsys.readouterr()
    assert calls == ["A.sol", "B.sol"] and models == ["gpt-first", "gpt-last"]
    first, failed, *pending, together = json.loads(out)
    assert first["input_tokens"] == 31 and failed["error"] == "You've hit your usage limit."
    assert [r["error"] for r in pending] == ["usage limit reached before this file was audited"] * 2
    coverage, = together["coverage"]
    assert together["error"] == "usage limit reached" and not coverage["checked"]
    assert coverage["reason"] == "Contracts were not checked together"
    assert err.lower().count("run again later") == 1 and sarif.is_file()
    with pytest.raises(RuntimeError, match="usage limit"):
        llm.complete("audit", Report)
    assert models == ["gpt-first", "gpt-last"] * 2


@pytest.mark.parametrize("as_json", [False, True])
@pytest.mark.parametrize("during_review", [False, True])
def test_audit_folder_keeps_reports_after_keyboard_interrupt(tmp_path, monkeypatch, capsys, as_json, during_review):
    for name in ("A.sol", "B.sol", "C.sol"):
        (tmp_path / name).write_text("contract C { function f() public {} }", encoding="utf-8")
    calls = []

    def audit(path, chaos):
        calls.append(path.name)
        if not during_review and path.name == "B.sol":
            raise KeyboardInterrupt
        return Report(target=str(path), input_tokens=31)

    def review(files, folder):
        assert during_review
        raise KeyboardInterrupt

    monkeypatch.setattr(agents, "audit", audit)
    monkeypatch.setattr(agents, "review", review)
    sarif = tmp_path / "report.sarif"
    args = ["audit", str(tmp_path), "--yes", "--sarif", str(sarif)]
    try:
        status = cli.main(args + (["--json"] if as_json else []))
    except KeyboardInterrupt:
        pytest.fail("folder audit did not handle KeyboardInterrupt")
    assert status == 130
    assert calls == (["A.sol", "B.sol", "C.sol"] if during_review else ["A.sol", "B.sol"])
    out = capsys.readouterr().out
    reason = "Contracts were not checked together"
    pending = "stopped before this file was audited"
    if as_json:
        reports = json.loads(out)
        assert [r["target"] for r in reports[:3]] == [str(tmp_path / f"{name}.sol") for name in "ABC"]
        assert reports[0]["input_tokens"] == 31
        assert [r["error"] for r in reports] == (["", "", "", "stopped"] if during_review else ["", "stopped", pending])
        if during_review:
            coverage, = reports[-1]["coverage"]
            assert not coverage["checked"] and coverage["reason"] == reason
    else:
        assert out.count("A.sol: 0 findings, 0 notes") == 1
        assert "Summary (3 files)" in out and "ERROR: stopped" in out
        assert (reason if during_review else pending) in out
    invocation = json.loads(sarif.read_bytes())["runs"][0]["invocations"][0]
    assert not invocation["executionSuccessful"]
    messages = [n["message"]["text"] for n in invocation["toolExecutionNotifications"]]
    assert any(message.endswith(": stopped") for message in messages)
    assert any((reason if during_review else pending) in message for message in messages)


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
    (index / "chunks.json").write_text('[{"id":"a","title":"A","text":"text","source":"test"}]', encoding="utf-8")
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


def test_setup_rebuilds_a_cut_off_search_manifest(checkout, monkeypatch):
    chunk = corpus.Chunk(id="a", title="A", text="text", source="test")
    monkeypatch.setattr(retrieval, "load_corpus", lambda _: [chunk])
    monkeypatch.setattr(retrieval, "embedder", lambda _: SimpleNamespace(
        encode=lambda *a, **k: SimpleNamespace(tolist=lambda: [[1.0]])))
    index = retrieval.Index(checkout.cache)
    manifest = index.path / "chunks.json"
    manifest.write_bytes(b"{")
    monkeypatch.setattr(setup.subprocess, "run", lambda *a, **k: retrieval.Index(checkout.cache))

    assert not doctor._past_bugs()[0]
    setup._search()
    assert doctor._past_bugs()[0]
    assert json.loads(manifest.read_bytes()) == [chunk.model_dump()]


@pytest.mark.parametrize("name", ["src/App.tsx", "vite.config.ts", "tsconfig.json", "package.json"])
def test_setup_rebuilds_the_page_after_an_update(checkout, monkeypatch, name):
    (checkout.web / "dist").mkdir()
    built = checkout.web / "dist" / "index.html"
    built.touch()
    os.utime(built, (1, 1))
    source = checkout.web / name
    source.parent.mkdir(exist_ok=True)
    source.touch()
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
