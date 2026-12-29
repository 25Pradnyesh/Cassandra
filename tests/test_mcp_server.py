import os
import shutil
import signal
import subprocess
import sys
import textwrap
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

import anyio
import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from solc_select.constants import SOLC_SELECT_DIR

from cassandra_audit.mcp_server import _process, tools


REPO = Path(__file__).resolve().parents[1]
VAULT = REPO / "tests" / "fixtures" / "vault"
UV = shutil.which("uv.exe" if os.name == "nt" else "uv")


@pytest.mark.parametrize("path", [
    "/elsewhere/Vault.sol", "\\elsewhere\\Vault.sol", "C:\\elsewhere\\Vault.sol",
    "C:Vault.sol", "//host/share/Vault.sol", "../Vault.sol", "nested/../Vault.sol",
    "nested\\..\\Vault.sol", ".. /Vault.sol", "Vault.sol:stream",
])
def test_reject_path_escapes(tmp_path, path):
    assert not tools.read_file(path, workspace=tmp_path)["ok"]
    assert not tools.list_files(path, workspace=tmp_path)["ok"]
    assert not tools.slither(path, workspace=tmp_path)["ok"]
    assert not tools.git_log(path, workspace=tmp_path)["ok"]


def test_reject_resolved_link_escape(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "Secret.sol").write_text("secret", encoding="utf-8")
    link = root / "link"
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(elsewhere), str(link))
    else:
        link.symlink_to(elsewhere, target_is_directory=True)

    assert not tools.read_file("link/Secret.sol", workspace=root)["ok"]
    assert not tools.slither("link/Secret.sol", workspace=root)["ok"]
    assert not tools.git_log("link/Secret.sol", workspace=root)["ok"]
    assert not tools.list_files("link/*.sol", workspace=root)["ok"]
    assert tools.list_files("**/*.sol", workspace=root) == {"ok": True, "files": []}


@pytest.mark.parametrize("value", ["--help", "-n", "HEAD --help", "HEAD:foo", "HEAD..main", "test.*"])
def test_reject_flag_injection(tmp_path, monkeypatch, value):
    def unexpected(*args, **kwargs):
        pytest.fail("Rejected inputs must never launch a tool")

    monkeypatch.setattr(_process, "run", unexpected)
    assert not tools.git_diff(value, workspace=tmp_path)["ok"]
    assert not tools.forge_test(value, workspace=tmp_path)["ok"]


def test_read_and_glob(tmp_path):
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "Other.sol").touch()
    (tmp_path / "Vault.sol").write_bytes(b"first\r\nsecond\r\nthird\r\n")
    assert tools.list_files("**/*.sol", workspace=tmp_path) == {
        "ok": True, "files": ["Vault.sol", "nested/Other.sol"],
    }
    assert tools.read_file("Vault.sol", 2, 2, workspace=tmp_path)["content"] == "second\r\n"
    assert tools.read_file("Vault.sol", 3, 2, workspace=tmp_path)["error"] == "invalid_range"


def test_process_timeout_kills_descendant(tmp_path, monkeypatch):
    started = tmp_path / "started"
    survived = tmp_path / "survived"
    child = (
        "from pathlib import Path; import sys, time; "
        "Path(sys.argv[1]).touch(); time.sleep(2); Path(sys.argv[2]).touch()"
    )
    parent = textwrap.dedent("""
        import subprocess
        import sys
        import time

        subprocess.Popen([sys.executable, '-c', *sys.argv[1:]])
        time.sleep(30)
    """)
    startup_deadline = time.monotonic() + 20

    def clock():
        return 2 if started.exists() or time.monotonic() >= startup_deadline else 0

    monkeypatch.setattr(_process, "monotonic", clock)
    monkeypatch.setattr(_process, "TIMEOUT", 1)
    args = ["-c", parent, child, str(started), str(survived)]
    result = _process.run(Path(sys.executable), args, REPO, dict(os.environ))
    assert result["error"] == "timeout", result
    assert started.exists()
    time.sleep(2.5)
    assert not survived.exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX process groups")
def test_stopping_the_server_kills_the_running_tool(tmp_path):
    pid_file = tmp_path / "pid"
    tool = textwrap.dedent("""
        import os
        import sys
        import time
        from pathlib import Path

        pid_file = Path(sys.argv[1])
        pending = pid_file.with_suffix(".tmp")
        pending.write_text(str(os.getpid()))
        pending.rename(pid_file)
        time.sleep(30)
    """)
    server_code = textwrap.dedent("""
        import os
        import sys
        from pathlib import Path
        from threading import Thread
        from cassandra_audit.mcp_server import _process

        _process.stop_tools_on_sigterm()
        worker = Thread(target=_process.run,
                        args=(Path(sys.executable), ["-c", *sys.argv[1:]], Path.cwd(), dict(os.environ)))
        worker.start()
        worker.join()
    """)
    with subprocess.Popen([sys.executable, "-c", server_code, tool, str(pid_file)], cwd=REPO,
                          env=dict(os.environ, PYTHONPATH=str(REPO / "src"))) as server:
        pid = None
        try:
            deadline = time.monotonic() + 10
            while not pid_file.exists() and server.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            assert pid_file.is_file()
            pid = int(pid_file.read_text())
            server.terminate()
            server.wait(timeout=5)
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)
        finally:
            if pid is not None:
                with suppress(ProcessLookupError):
                    os.killpg(pid, signal.SIGKILL)
            if server.poll() is None:
                server.kill()


def test_process_output_cap(monkeypatch):
    monkeypatch.setattr(_process, "OUTPUT_LIMIT", 256)
    args = ["--no-cache", "run", "--no-sync", "python", "-B", "-c", "import sys; sys.stderr.write('x'*8192)"]
    result = _process.run(Path(UV), args, REPO, dict(os.environ))
    assert result["error"] == "output_limit", result


def test_forge_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "_executable", lambda *_: None)
    result = tools.forge_build(workspace=tmp_path)
    assert result["error"] == "tool_missing"
    assert "forge" in result["message"]


def test_reject_external_solidity_import(tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    root.mkdir()
    (tmp_path / "Other.sol").write_text("contract Other {}", encoding="utf-8")
    (root / "Example.sol").write_text('import "../Other.sol";', encoding="utf-8")
    monkeypatch.setattr(tools, "_executable", lambda *_: Path("tool"))

    def unexpected(*args, **kwargs):
        pytest.fail("An escaping import must be rejected before invoking the tool")

    monkeypatch.setattr(_process, "run", unexpected)
    for result, why in ((tools.slither("Example.sol", workspace=root), "import not found: ../Other.sol"),
                        (tools.forge_build(workspace=root), "outside the workspace")):
        assert not result["ok"]
        assert why in result["message"]


def test_forge_stages_safe_config_and_environment(tmp_path, monkeypatch):
    (tmp_path / "contracts").mkdir()
    (tmp_path / "contracts" / "Example.sol").write_text("pragma solidity ^0.8.0;", encoding="utf-8")
    (tmp_path / "foundry.toml").write_text(
        '[profile.default]\nffi = true\nsrc = "contracts"\nout = "../escape"\n'
        'fs_permissions = [{access = "read-write", path = "/"}]\n',
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text("WORKSPACE_TOKEN=test-value", encoding="utf-8")
    monkeypatch.setenv("CASSANDRA_TEST_SECRET", "parent-only")
    monkeypatch.setenv("FOUNDRY_FFI", "true")
    monkeypatch.setattr(tools, "_executable", lambda *_: Path("forge"))
    monkeypatch.setattr(tools, "_compiler", lambda specs, tmp: tmp / "solc")

    def verify(exe, args, cwd, env):
        config = tomllib.loads((cwd / "foundry.toml").read_text(encoding="utf-8"))["profile"]["default"]
        assert config["ffi"] is False and config["fs_permissions"] == []
        assert "out" not in config
        assert (cwd / config["src"] / "Example.sol").is_file()
        assert cwd != tmp_path and not (cwd / ".env").exists()
        assert env["FOUNDRY_FFI"] == "false"
        assert "CASSANDRA_TEST_SECRET" not in env
        assert args[0] == "test" and args[-2:] == ["--match-test", r"^testWithdraw\("]
        return {"ok": True, "stdout": "[PASS] testWithdraw() (gas: 1)"}

    monkeypatch.setattr(_process, "run", verify)
    assert tools.forge_test("testWithdraw", workspace=tmp_path)["ok"]


def test_tool_process_environments_exclude_api_key(tmp_path, monkeypatch):
    (tmp_path / ".git" / "objects").mkdir(parents=True)
    (tmp_path / "Example.sol").write_text("pragma solidity ^0.8.0;", encoding="utf-8")
    monkeypatch.setenv("CASSANDRA_API_KEY", "parent-only")
    monkeypatch.setattr(tools, "_executable", lambda name, *_: Path(name))
    monkeypatch.setattr(tools, "_compiler", lambda specs, tmp: tmp / "solc")
    seen = []

    def verify(exe, args, cwd, env, **kwargs):
        assert "CASSANDRA_API_KEY" not in env
        seen.append(exe.name)
        return {"ok": True, "stdout": '{"success": true, "results": {"detectors": []}}'}

    monkeypatch.setattr(_process, "run", verify)
    assert tools.slither("Example.sol", workspace=tmp_path)["ok"]
    assert tools.forge_build(workspace=tmp_path)["ok"]
    assert tools.git_log(workspace=tmp_path)["ok"]
    assert seen == ["slither", "forge", "git"]


def test_real_slither_on_legacy_vault_and_modern_contract(tmp_path):
    (tmp_path / "solc").mkdir()
    if tools._compiler(["0.4.25"], tmp_path / "solc") is None:
        pytest.skip("compiler missing; run: uv run solc-select install 0.4.25")
    global_version = SOLC_SELECT_DIR / "global-version"
    initial = global_version.read_bytes() if global_version.exists() else None
    (tmp_path / "Modern.sol").write_text(
        'pragma solidity >=0.8.0 <0.9.0; import "./Dependency.sol"; contract Modern is Dependency {}',
        encoding="utf-8",
    )
    (tmp_path / "Dependency.sol").write_text(
        "pragma solidity ^0.8.28; contract Dependency {}",
        encoding="utf-8",
    )
    with ThreadPoolExecutor() as pool:
        legacy = pool.submit(tools.slither, "Vault.sol", workspace=VAULT)
        modern = pool.submit(tools.slither, "Modern.sol", workspace=tmp_path)
        result = legacy.result()
        modern_result = modern.result()
    assert result["ok"], result
    reentrancy = next(finding for finding in result["findings"] if finding["check"] == "reentrancy-eth")
    assert set(reentrancy) == {"check", "impact", "confidence", "function", "lines", "description"}
    assert reentrancy["function"] == "withdraw" and 13 in reentrancy["lines"]
    assert modern_result["ok"], modern_result
    assert (global_version.read_bytes() if global_version.exists() else None) == initial


def test_real_stdio_mcp_round_trip():
    async def round_trip():
        params = StdioServerParameters(
            command=UV,
            args=["--no-cache", "run", "--no-sync", "python", "-B", "-m", "cassandra_audit.mcp_server", str(VAULT)],
            cwd=REPO,
        )
        with anyio.fail_after(30):
            async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
                await session.initialize()
                listed = await session.list_tools()
                assert {tool.name for tool in listed.tools} == {
                    "slither", "forge_build", "forge_test", "git_log", "git_diff", "list_files", "read_file",
                }
                assert all("workspace" not in tool.input_schema.get("properties", {}) for tool in listed.tools)
                response = await session.call_tool("read_file", {"path": "Vault.sol", "start": 1, "end": 1})
                assert not response.is_error
                assert response.structured_content["content"].strip() == "pragma solidity 0.4.25;"
                rejection = await session.call_tool("read_file", {"path": "../Vault.sol"})
                assert rejection.structured_content["error"] == "invalid_path"

    anyio.run(round_trip)


@pytest.mark.skipif(tools._executable("forge", REPO / "tests") is None, reason="forge not installed")
def test_forge_confirms_only_a_working_exploit():
    exploit = REPO / "tests/fixtures/exploit"
    build = tools.forge_build(workspace=exploit)
    assert build["ok"], build
    drained = tools.forge_test("test_drain", workspace=exploit)
    assert drained["ok"] and "[PASS] test_drain()" in drained["stdout"], drained
    assert not tools.forge_test("test_wrong_claim", workspace=exploit)["ok"]
    # The fixture's foundry.toml asks for shell access; the server must override it.
    blocked = tools.forge_test("test_shell_is_blocked", workspace=exploit)
    assert not blocked["ok"] and "ffi" in blocked["stdout"].lower(), blocked
    for name in ("test_nothing", "test_dra"):  # forge exits 0 here although nothing ran
        assert tools.forge_test(name, workspace=exploit)["error"] == "test_not_run"


@pytest.mark.parametrize("comment", ["// slither-disable-next-line all", "// slither-disable-start all", "/* é slither-disable-end all */"])
def test_a_comment_cannot_silence_slither(tmp_path, comment):
    (tmp_path / "slither-disable.sol").write_text("pragma solidity ^0.8.0;\ncontract B {}\n")
    (tmp_path / "A.sol").write_text(encoding="utf-8", data='pragma solidity ^0.8.0;\nimport "./slither-disable.sol";\ncontract A is B {\n'
                                    f"function f() public view {{\n{comment}\nrequire(tx.origin == address(1)); }} }}\n")
    result = tools.slither("A.sol", workspace=tmp_path)
    assert result["ok"] and any(f["check"] == "tx-origin" for f in result["findings"]), result


def test_transient_storage_compiles_with_the_first_version_that_knows_it(tmp_path):
    if tools._compiler(["0.8.24"], tmp_path) is None:
        pytest.skip("needs solc 0.8.24")
    (tmp_path / "A.sol").write_text("pragma solidity 0.8.24;\ncontract A { function f() external { assembly { tstore(0, 1) } } }\n")
    assert tools.slither("A.sol", workspace=tmp_path)["ok"]


def test_a_contract_too_large_for_the_plain_compiler_is_still_read(tmp_path):
    names = [f"v{i}" for i in range(20)]
    (tmp_path / "A.sol").write_text("pragma solidity ^0.8.20;\ncontract A { function f(uint x) external view returns (uint) {\n"
                                    + "".join(f"uint {n} = x * {i} + block.number;\n" for i, n in enumerate(names))
                                    + "require(tx.origin == address(1)); return " + " ^ ".join(names) + "; } }\n")
    result = tools.slither("A.sol", workspace=tmp_path)
    assert result["ok"] and any(f["check"] == "tx-origin" for f in result["findings"]), result


def test_a_compile_error_is_named(tmp_path):
    (tmp_path / "A.sol").write_text("pragma solidity ^0.8.0;\ncontract A { uint x = missing; }\n")
    result = tools.slither("A.sol", workspace=tmp_path)
    assert result["error"] == "compile_failed" and "missing" not in result.get("stdout", "") and "A.sol:2" in result["message"], result


def test_slither_decides_whether_a_contract_compiles(tmp_path, monkeypatch):
    """The compiler is only asked for a reason after Slither failed, so a wrong answer cannot lose results."""
    (tmp_path / "A.sol").write_text("pragma solidity ^0.8.0;\ncontract A {}\n")
    ran, real = [], _process.run
    monkeypatch.setattr(_process, "run", lambda exe, *a, **k: ran.append(exe.stem) or real(exe, *a, **k))
    assert tools.slither("A.sol", workspace=tmp_path)["ok"] and ran == ["slither"]


def test_a_warning_is_not_taken_for_a_compile_error(tmp_path):
    (tmp_path / "A.sol").write_text("pragma solidity ^0.8.0;\ncontract A { function f() public {\nuint u; // Error: Stack too deep\n} }\n")
    assert tools.slither("A.sol", workspace=tmp_path)["ok"]


def test_a_file_name_cannot_be_a_compiler_option(tmp_path):
    (tmp_path / "--evm-version=cancun.sol").write_text("pragma solidity ^0.8.0; contract A {}")
    assert "as an option" in tools.slither("--evm-version=cancun.sol", workspace=tmp_path)["message"]


def test_a_finding_that_starts_in_an_imported_file_is_kept():
    def element(kind, name, file, line):
        return {"type": kind, "name": name, "source_mapping": {"filename_relative": file, "lines": [line]}}

    found = {"check": "x", "impact": "High", "confidence": "High", "description": "d", "elements": [
        element("function", "base", "Base.sol", 3), element("function", "child", "Child.sol", 7)]}
    result = tools._detectors({"results": {"detectors": [found]}}, "Child.sol")
    assert [(f["function"], f["lines"]) for f in result] == [("child", [7])]
    assert tools._detectors({"results": {"detectors": [found]}}, "Other.sol") == []


@pytest.mark.parametrize("folder", ["a --allow-paths b", "--output-dir"])
def test_an_import_cannot_add_a_compiler_option(tmp_path, folder):
    (tmp_path / "lib" / folder).mkdir(parents=True)
    (tmp_path / "lib" / folder / "X.sol").write_text("contract X {}")
    (tmp_path / "A.sol").write_text(f'import "{folder}/X.sol"; contract A is X {{}}')
    with pytest.raises(ValueError, match="read as an option"):
        tools._stage_slither(tmp_path, tmp_path / "A.sol", tmp_path / "staged")


def test_a_silent_download_server_is_not_waited_for(tmp_path, monkeypatch):
    seen = []

    def send(self, request, **kw):
        seen.append(kw["timeout"])
        raise OSError("silent")

    monkeypatch.setattr(tools.HTTPAdapter, "send", send)
    monkeypatch.setattr(tools, "ARTIFACTS_DIR", tmp_path)
    assert tools._download(["0.8.20"], tmp_path) is None
    assert seen and set(seen) == {(10, 60)} and tools.HTTPAdapter.send is send


def test_a_missing_compiler_is_downloaded_once_and_a_bad_one_never_kept(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    (tmp_path / "home").mkdir()
    monkeypatch.setattr(tools, "ARTIFACTS_DIR", cache)
    monkeypatch.setattr(tools.sys, "prefix", str(tmp_path / "home"))
    monkeypatch.setattr(tools.Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(tools.solc_select, "get_available_versions", lambda: {"0.8.19": "", "0.8.20": "", "0.8.21": ""})
    broken = True

    def install(versions, silent):
        assert versions == ["0.8.20"]
        entry = tools.solc_select.ARTIFACTS_DIR / "solc-0.8.20"
        entry.mkdir()
        (entry / "solc-0.8.20").write_bytes(b"binary")
        if broken:
            raise tools.argparse.ArgumentTypeError("checksum mismatch")
        return True

    monkeypatch.setattr(tools.solc_select, "install_artifacts", install)
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
    assert tools._download_compiler(["0.8.20"], tmp_path / "one") is None
    assert list(cache.iterdir()) == []
    broken = False
    assert tools._download_compiler(["0.8.20"], tmp_path / "two").read_bytes() == b"binary"
    assert [p.name for p in cache.iterdir()] == ["solc-0.8.20"]
