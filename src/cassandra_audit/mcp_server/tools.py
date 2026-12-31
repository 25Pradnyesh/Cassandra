"""Workspace-scoped audit tools, usable without an MCP transport."""

import argparse
import contextlib
import json
import ntpath
import os
import re
import shutil
import sys
import sysconfig
import tomllib
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from threading import Lock

from requests.adapters import HTTPAdapter
from solc_select import solc_select
from solc_select.constants import ARTIFACTS_DIR

from cassandra_audit.project import SOURCE_TOKEN, directives, load

from . import _process


_SLITHER_EFFECTS = Path(__file__).with_name("_slither_effects.py").resolve()


def _reserved(part: str) -> bool:
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(part)
    return PureWindowsPath(part).is_reserved()


def _error(code: str, message: str) -> dict:
    return {"ok": False, "error": code, "message": message}


def _root(workspace: str | Path) -> Path:
    root = Path(workspace).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Workspace must be a directory")
    return root


def _relative(value: str) -> Path:
    parts = value.replace("\\", "/").split("/")
    if (
        not value or value.startswith(("/", "\\")) or ":" in value
        or any(ord(char) < 32 for char in value)
        or any(part == ".." or (part != "." and part.endswith((".", " "))) for part in parts)
        or any(_reserved(part) for part in parts if part and part != ".")
    ):
        raise ValueError("Expected a workspace-relative path without parent traversal")
    return Path(*parts)


def _path(root: Path, value: str) -> Path:
    resolved = (root / _relative(value)).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Path resolves outside the workspace")
    return resolved


def _linked(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _files(root: Path, *, skip_hidden: bool = False):
    for directory, dirs, files in root.walk():
        dirs[:] = sorted(
            name for name in dirs
            if not _linked(directory / name) and not (skip_hidden and name.startswith("."))
        )
        for name in sorted(files):
            path = directory / name
            if (not skip_hidden or not name.startswith(".")) and not _linked(path) and path.is_file():
                yield path


def _executable(name: str, root: Path) -> Path | None:
    scripts = Path(sysconfig.get_path("scripts")).resolve()
    filename = name + (".exe" if os.name == "nt" else "")
    for directory in (scripts, *(Path(part) for part in os.get_exec_path() if part)):
        if not directory.is_absolute():
            continue
        exe = (directory / filename).resolve()
        if name != "slither" and exe.is_relative_to(root):
            continue
        if name == "slither" and exe.is_relative_to(root) and exe.parent != scripts:
            continue
        if exe.is_file() and os.access(exe, os.X_OK):
            return exe
    return None


def _environment(scratch: Path) -> dict[str, str]:
    home = scratch / "home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": os.defpath, "PYTHONUTF8": "1"}
    if os.name == "nt":
        windows = os.environ["SystemRoot"]
        env.update(
            SystemRoot=windows, PATH=str(Path(windows) / "System32"),
            USERPROFILE=str(home), APPDATA=str(home), LOCALAPPDATA=str(home),
            TMP=str(scratch), TEMP=str(scratch),
        )
    else:
        env["TMPDIR"] = str(scratch)
    return env


_TEST_NAME = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")


_CONSTRAINT = re.compile(r"(\^|~|>=|<=|>|<|=)?\s*v?(\d+|[xX*])(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?")


def satisfies(version: tuple[int, ...], spec: str) -> bool:
    spec = " ".join(spec.split())  # long runs of spaces would cost quadratic time
    for alternative in spec.split("||"):
        alternative = alternative.strip()
        range_match = re.fullmatch(r"(\d+\.\d+\.\d+)\s+-\s+(\d+\.\d+\.\d+)", alternative)
        if range_match:
            low, high = (tuple(map(int, number.split("."))) for number in range_match.groups())
            if low <= version <= high:
                return True
            continue
        matches = list(_CONSTRAINT.finditer(alternative))
        if not matches or _CONSTRAINT.sub("", alternative).strip():
            raise ValueError(f"Unsupported Solidity pragma: {spec}")
        for match in matches:
            op, *parts = match.groups()
            prefix = tuple(int(part) for part in parts if part and part.isdecimal())
            base = (*prefix, *(0 for _ in range(3 - len(prefix))))
            if op == "^":
                pivot = next((i for i, part in enumerate(base) if part), max(0, len(prefix) - 1))
                compatible = version >= base and version[:pivot + 1] == base[:pivot + 1]
            elif op == "~":
                width = min(2, len(prefix))
                compatible = version >= base and version[:width] == base[:width]
            elif op in (">", ">=", "<", "<="):
                left, right = version, base
                if op in (">", "<=") and len(prefix) < 3:
                    left, right = version[:len(prefix)], prefix
                compatible = {">": left > right, ">=": left >= right, "<": left < right, "<=": left <= right}[op]
            else:
                compatible = version[:len(prefix)] == prefix
            if not compatible:
                break
        else:
            return True
    return False


def _compiler(specs: list[str], scratch: Path) -> Path | None:
    candidates = []
    # solc-select only finds the venv's compilers when VIRTUAL_ENV is set (uv run), so look there too.
    homes = (Path(sys.prefix), Path.home())
    for cache in {ARTIFACTS_DIR, *(home / ".solc-select" / "artifacts" for home in homes)}:
        for entry in cache.glob("solc-*"):
            version = entry.name.removeprefix("solc-")
            binary = entry / entry.name
            if re.fullmatch(r"\d+\.\d+\.\d+", version) and binary.is_file():
                candidates.append((tuple(map(int, version.split("."))), binary))
    for version, binary in sorted(candidates, reverse=True):
        if all(satisfies(version, spec) for spec in specs):
            if os.name != "nt":
                return binary
            # solc-select omits the executable suffix and older builds ship adjacent DLLs.
            compiler = scratch / f"{binary.name}.exe"
            shutil.copyfile(binary, compiler)
            for dll in binary.parent.glob("*.dll"):
                shutil.copyfile(dll, scratch / dll.name)
            return compiler
    return None


_downloading = Lock()  # solc-select's folder is a global


def _download_compiler(specs: list[str], scratch: Path) -> Path | None:
    with _downloading:
        return _compiler(specs, scratch) or _download(specs, scratch)


def _download(specs: list[str], scratch: Path) -> Path | None:
    """Fetch the newest official release that fits. solc-select checks its checksum."""
    if not specs:
        return None
    staged = scratch / "download"
    staged.mkdir()
    kept = solc_select.ARTIFACTS_DIR
    # Built aside and renamed: a cut-off download must not be taken for a compiler next time.
    solc_select.ARTIFACTS_DIR = staged
    send = HTTPAdapter.send
    # solc-select sets a timeout that requests ignores, so a silent server would hang the audit.
    HTTPAdapter.send = lambda self, request, **kw: send(self, request, **kw | {"timeout": (10, 60)})
    try:
        with contextlib.redirect_stdout(sys.stderr):  # stdout carries the MCP protocol
            versions = [tuple(map(int, v.split("."))) for v in solc_select.get_available_versions()]
            best = max((v for v in versions if all(satisfies(v, spec) for spec in specs)), default=None)
            if best is None or not solc_select.install_artifacts([".".join(map(str, best))], silent=True):
                return None
        name = "solc-" + ".".join(map(str, best))
        partial = ARTIFACTS_DIR / f"{name}.{os.getpid()}.partial"
        shutil.copytree(staged / name, partial)
        with contextlib.suppress(OSError):  # another audit put it there first
            partial.rename(ARTIFACTS_DIR / name)
        shutil.rmtree(partial, ignore_errors=True)
    except (OSError, ValueError, KeyError, argparse.ArgumentTypeError) as exc:  # offline, or a bad checksum
        print(f"compiler download failed: {exc}", file=sys.stderr)
        return None
    finally:
        solc_select.ARTIFACTS_DIR = kept
        HTTPAdapter.send = send
    return _compiler(specs, scratch)


def _import_path(root: Path, source: Path, value: str) -> Path:
    if not value or value.startswith("/") or ":" in value or "\\" in value:
        raise ValueError("Solidity imports must be workspace-relative paths")
    parent = source.parent if value.startswith(("./", "../")) else root
    dependency = parent / value
    normalized = Path(os.path.abspath(dependency))
    resolved = dependency.resolve()
    if not normalized.is_relative_to(root) or not resolved.is_relative_to(root):
        raise ValueError("Solidity import resolves outside the workspace")
    _relative(normalized.relative_to(root).as_posix())
    if resolved != normalized:
        raise ValueError("Solidity imports through links are unsupported")
    return resolved


def _no_switches(data: bytes) -> bytes:
    """A comment in the audited file must not switch detectors off, or stop Slither with an unmatched start."""
    return SOURCE_TOKEN.sub(lambda t: t[0].replace("slither-disable", "slither-ignored") if t[0][0] == "/" else t[0],
                            data.decode("latin-1")).encode("latin-1")


def _stage_slither(root: Path, file: Path, project: Path) -> tuple[list[str], list[str]]:
    """Copy the contract and its imports; return their pragmas and the remappings solc needs."""
    found = load(file, root)
    if found.missing:
        raise ValueError(f"import not found: {', '.join(found.missing)[:200]}. Install the project's libraries, "
                         "or flatten the contract into one file, for example with `forge flatten`")
    for remap in found.remaps:  # each becomes one argument of the compiler
        if remap.startswith("-"):
            raise ValueError(f"an import path the compiler could read as an option: {remap[:200]!r}")
    specs = []
    for source, data in found.files.items():
        name = source.relative_to(root)
        if "," in name.as_posix() and len(found.files) > 1:
            raise ValueError(f"a comma in a path stops the compiler: {name.as_posix()}")
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_no_switches(data))
        specs += [value for kind, value in directives(data.decode("utf-8", "replace")) if kind == "pragma"]
    return list(dict.fromkeys(specs)), found.remaps


def _detectors(payload: dict, target: str) -> list[dict]:
    """Findings about the target file; Slither also reports on everything it imports."""
    findings = []
    for detector in (payload.get("results") or {}).get("detectors", []):
        elements = [item for item in detector.get("elements", [])
                    if (item.get("source_mapping") or {}).get("filename_relative") == target]
        if not elements:
            continue
        function = next((item for item in elements if item.get("type") == "function"), None)
        main = function or elements[0]
        parent = (main.get("type_specific_fields") or {}).get("parent") or {}
        if function is None and parent.get("type") == "function":
            function = parent
        lines = {line for item in elements for line in item["source_mapping"].get("lines", [])}
        findings.append({
            "check": detector["check"],
            "impact": detector["impact"],
            "confidence": detector["confidence"],
            "function": (function or {}).get("name", ""),
            "lines": sorted(lines),
            "description": detector["description"].strip(),
        })
    return findings


def slither(path: str, *, workspace: str | Path) -> dict:
    """Run Slither on a workspace Solidity file and return detector results and source effects."""
    try:
        root = _root(workspace)
        source = _path(root, path)
        if not source.is_file() or source.suffix != ".sol":
            return _error("invalid_path", "Expected a workspace .sol file")
        exe = _executable("slither", root)
        if exe is None:
            return _error("tool_missing", "slither is not installed or on PATH")
        with TemporaryDirectory(prefix="cassandra-slither-") as tmp:
            scratch = Path(tmp)
            project = scratch / "project"
            specs, remaps = _stage_slither(root, source, project)
            solc = _compiler(specs, scratch) or _download_compiler(specs, scratch)
            if solc is None:
                return _error("compiler_missing", f"No compiler fits and none could be downloaded. Try `uv run solc-select install VERSION`. Pragmas: {', '.join(dict.fromkeys(specs))}")
            # Relative names, so that solc gives a file one name however it is imported.
            target = source.relative_to(root).as_posix()
            if target.startswith("-"):
                raise ValueError("the compiler would read this file name as an option")
            env = _environment(scratch)
            env["PYTHONSAFEPATH"] = "1"
            # 0.8.24 knows the instructions of the Cancun upgrade but refuses them unless asked; later ones do not.
            options = ["--evm-version", "cancun"] if solc.name.startswith("solc-0.8.24") else []
            config = scratch / "slither.json"  # on the command line Slither would split remappings at their spaces
            config.write_text(json.dumps({"solc_remaps": remaps}), encoding="utf-8")
            effects_file = scratch / "effects.json"
            local_slither = exe.parent == Path(sysconfig.get_path("scripts")).resolve()
            launcher = Path(sys.executable) if local_slither else exe
            prefix = ["-I", "-X", "utf8", "-B", str(_SLITHER_EFFECTS), str(effects_file)] if local_slither else []

            def run() -> dict:
                return _process.run(launcher, [
                    *prefix,
                    target, "--compile-force-framework", "solc", "--solc", str(solc),
                    "--config-file", str(config),
                    *([f"--solc-args={' '.join(options)}"] if options else []),
                    "--json", "-", "--json-types", "detectors", "--fail-none",
                    "--include-paths", re.escape(target),  # leave the libraries out
                ], project, env, limit=16 * 1024 * 1024)  # it wrote 1.6 MB about one real contract

            result = run()
            if result.get("returncode") and not result["stdout"]:  # Slither does not say why, the compiler does
                check = _process.run(solc, [*remaps, target, *options, "--allow-paths", ".", "--bin"], project, env)
                error = re.search(r"^(?:.+:\d+:\d+: )?\w*Error: .+(?:\n.+)?", check.get("stderr", ""), re.M)
                reason = " ".join(error[0].split())[:500] if check.get("returncode") and error else ""
                if "Error: Stack too deep" in reason and "--via-ir" in _process.run(solc, ["--help"], project, env).get("stdout", ""):
                    options += ["--via-ir", "--optimize"]  # a large contract; its project sets via_ir
                    result = run()
                elif reason:
                    return _error("compile_failed", reason)
            if "returncode" not in result:
                return result
            try:
                payload = json.loads(result["stdout"])
            except json.JSONDecodeError:
                if not result["ok"]:
                    return result
                return _error("invalid_output", "Slither did not return JSON")
            if not payload.get("success"):
                return _error("command_failed", payload.get("error") or result["stderr"] or "Slither failed")
            effects = None
            if local_slither:
                with contextlib.suppress(OSError, ValueError):
                    effects = json.loads(effects_file.read_text(encoding="utf-8"))
            return {"ok": True, "findings": _detectors(payload, target), "effects": effects}
    except (OSError, ValueError, RuntimeError) as exc:
        return _error("slither_error", str(exc))


def _forge(root: Path, command: str, match_test: str | None = None) -> dict:
    exe = _executable("forge", root)
    if exe is None:
        return _error("tool_missing", "forge is not installed or on PATH")
    with TemporaryDirectory(prefix="cassandra-forge-") as tmp:
        scratch = Path(tmp)
        project = scratch / "project"
        project.mkdir()
        config_path = _path(root, "foundry.toml")
        config = tomllib.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
        profile = config.get("profile", {}).get("default", {})
        config.update(profile)
        settings = ['[profile.default]', 'ffi = false', 'fs_permissions = []', 'offline = true']
        for key, default in (("src", "src"), ("test", "test"), ("script", "script"), ("libs", ["lib"])):
            value = config.get(key, default)
            paths = value if key == "libs" else [value]
            for path in paths:
                _path(root, path)
            settings.append(f"{key} = {json.dumps(value)}")
        for key in ("optimizer", "optimizer_runs", "via_ir", "evm_version"):
            if isinstance(value := config.get(key), (bool, int, str)):
                settings.append(f"{key} = {json.dumps(value)}")
        remap_file = _path(root, "remappings.txt")
        remappings = list(config.get("remappings", []))
        if remap_file.is_file():
            remappings.extend(remap_file.read_text(encoding="utf-8").splitlines())
        remappings = [value.strip() for value in remappings if value.strip() and not value.lstrip().startswith("#")]
        for remapping in remappings:
            prefix, sep, target = remapping.partition("=")
            if not prefix or not sep:
                raise ValueError("Expected a Foundry remapping in prefix=path form")
            _path(root, target)
        settings.append(f"remappings = {json.dumps(remappings)}")

        specs = []
        for source in _files(root, skip_hidden=True):
            if source.suffix != ".sol":
                continue
            target = project / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = source.read_bytes()
            target.write_bytes(data)
            for kind, value in directives(data.decode("utf-8")):
                if kind == "pragma":
                    specs.append(value)
                else:
                    _import_path(project, target, value)
        if (version := config.get("solc", config.get("solc_version"))) is not None:
            if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
                return _error("invalid_config", "Custom compiler paths are unsupported; configure a solc version")
            specs.append(version)
        solc = _compiler(list(dict.fromkeys(specs)), scratch)
        if solc is None:
            return _error("compiler_missing", "Install a compatible compiler with solc-select install VERSION")
        generated = project / "foundry.toml"
        generated.write_text("\n".join(settings) + "\n", encoding="utf-8")
        env = _environment(scratch)
        env.update(FOUNDRY_CONFIG=str(generated), FOUNDRY_FFI="false", FOUNDRY_FS_PERMISSIONS="[]")
        args = [command, "--root", str(project), "--offline", "--use", str(solc)]
        if match_test is not None:
            # Forge matches the full signature, e.g. test_drain().
            args.extend(("--match-test", f"^{re.escape(match_test)}\\("))
        result = _process.run(exe, args, project, env)
        # Forge exits 0 when nothing matched, which must never read as a passing exploit.
        if match_test is not None and result["ok"] and not re.search(
                rf"\[PASS\] {re.escape(match_test)}\(", result["stdout"]):
            return {**result, "ok": False, "error": "test_not_run",
                    "message": f"No passing result for {match_test}"}
        return result


def forge_build(*, workspace: str | Path) -> dict:
    """Build a staged Foundry project with FFI disabled."""
    try:
        return _forge(_root(workspace), "build")
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        return _error("forge_error", str(exc))


def forge_test(match_test: str, *, workspace: str | Path) -> dict:
    """Run a named Foundry test with FFI disabled."""
    if not _TEST_NAME.fullmatch(match_test):
        return _error("invalid_test_name", "Expected a Solidity test function name")
    try:
        return _forge(_root(workspace), "test", match_test)
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        return _error("forge_error", str(exc))
