"""Workspace-scoped audit tools, usable without an MCP transport."""

import argparse
import contextlib
import fnmatch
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

from solc_select import solc_select
from solc_select.constants import ARTIFACTS_DIR

from . import _process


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


def _relative(value: str, *, pattern: bool = False) -> Path:
    parts = value.replace("\\", "/").split("/")
    if (
        not value or value.startswith(("/", "\\")) or ":" in value
        or any(ord(char) < 32 for char in value)
        or any(part == ".." or (part != "." and part.endswith((".", " "))) for part in parts)
        or (not pattern and any(_reserved(part) for part in parts if part and part != "."))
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


def _glob(parts: tuple[str, ...], pattern: tuple[str, ...]) -> bool:
    positions = {0}
    for component in pattern:
        if not positions:
            return False
        if component == "**":
            positions = set(range(min(positions), len(parts) + 1))
        else:
            positions = {
                i + 1 for i in positions if i < len(parts) and fnmatch.fnmatchcase(parts[i], component)
            }
    return len(parts) in positions


def list_files(pattern: str = "**/*", *, workspace: str | Path) -> dict:
    """List files matching a workspace-relative glob."""
    try:
        root = _root(workspace)
        glob = _relative(pattern, pattern=True).parts
        literal = []
        for part in glob:
            if any(char in part for char in "*?["):
                break
            literal.append(part)
        _path(root, "/".join(literal) or ".")
        paths, size = [], 0
        for path in _files(root, skip_hidden=True):
            relative = path.relative_to(root)
            if _glob(relative.parts, glob):
                name = relative.as_posix()
                size += len(json.dumps(name)) + 2
                if size > _process.OUTPUT_LIMIT:
                    return _error("output_limit", "File listing exceeds the output cap")
                paths.append(name)
        return {"ok": True, "files": sorted(paths)}
    except (OSError, ValueError, RuntimeError) as exc:
        return _error("invalid_path", str(exc))


def read_file(path: str, start: int = 1, end: int | None = None, *, workspace: str | Path) -> dict:
    """Read an inclusive, one-based range from a workspace text file."""
    if start < 1 or (end is not None and end < start):
        return _error("invalid_range", "Expected 1 <= start <= end")
    try:
        file = _path(_root(workspace), path)
        if not file.is_file():
            return _error("invalid_path", "Expected a regular workspace file")
        output = bytearray()
        with file.open("rb") as stream:
            number = 1
            while end is None or number <= end:
                line = stream.readline(_process.OUTPUT_LIMIT + 1)
                if not line:
                    break
                if len(line) > _process.OUTPUT_LIMIT:
                    return _error("output_limit", "A file line exceeds the output cap")
                if number >= start:
                    output.extend(line)
                    if len(output) > _process.OUTPUT_LIMIT:
                        return _error("output_limit", "File excerpt exceeds the output cap")
                number += 1
        return {"ok": True, "content": output.decode("utf-8", errors="replace")}
    except (OSError, ValueError, RuntimeError) as exc:
        return _error("invalid_path", str(exc))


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


_REVISION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*(?:[~^][0-9]*)*")
_TEST_NAME = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")


def _git(root: Path, args: list[str]) -> dict:
    exe = _executable("git", root)
    if exe is None:
        return _error("tool_missing", "git is not installed or on PATH")
    metadata = root / ".git"
    if _linked(metadata) or not metadata.is_dir():
        return _error("invalid_workspace", "Workspace must contain its own .git directory")
    objects = metadata / "objects"
    if _linked(objects) or not objects.is_dir():
        return _error("invalid_workspace", "Git objects must be inside the workspace")
    for directory, dirs, files in objects.walk(follow_symlinks=False):
        if any(_linked(directory / name) for name in (*dirs, *files)):
            return _error("invalid_workspace", "Git object links are unsupported")
    for name in ("alternates", "http-alternates"):
        if (objects / "info" / name).exists():
            return _error("invalid_workspace", "Git object alternates are unsupported")

    with TemporaryDirectory(prefix="cassandra-git-") as tmp:
        scratch = Path(tmp)
        clean_git = scratch / "repository"
        worktree = scratch / "worktree"
        worktree.mkdir()
        for name in ("objects", "refs"):
            (clean_git / name).mkdir(parents=True, exist_ok=True)
        # Isolate execution from local Git config, filters, hooks, and replace refs.
        for name in ("HEAD", "packed-refs", "shallow", "index", "refs"):
            source = metadata / name
            if _linked(source):
                return _error("invalid_workspace", "Git metadata links are unsupported")
            if source.is_file():
                shutil.copyfile(source, clean_git / name)
            elif source.is_dir():
                for file in _files(source):
                    target = clean_git / file.relative_to(metadata)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(file, target)
        for index in metadata.glob("sharedindex.*"):
            if _linked(index):
                return _error("invalid_workspace", "Git index links are unsupported")
            shutil.copyfile(index, clean_git / index.name)
        env = _environment(scratch)
        env.update(
            GIT_OBJECT_DIRECTORY=str(objects), GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1",
            GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0",
        )
        git_args = [
            "--no-pager", "--literal-pathspecs", "--git-dir", str(clean_git),
            "--work-tree", str(worktree),
        ]
        if args[0] == "diff":
            tracked = _process.run(exe, [*git_args, "ls-files", "--cached", "-z"], worktree, env)
            if not tracked["ok"]:
                return tracked
            for path in dict.fromkeys(tracked["stdout"].rstrip("\0").split("\0")):
                if not path:
                    continue
                relative = _relative(path)
                source = _path(root, path)
                if _linked(root / relative):
                    return _error("invalid_workspace", "Tracked file links are unsupported")
                if source.is_file():
                    target = worktree / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
        return _process.run(exe, [*git_args, *args], worktree, env)


def git_log(path: str = ".", *, workspace: str | Path) -> dict:
    """Show recent Git commits touching a workspace path."""
    try:
        root = _root(workspace)
        relative = _path(root, path).relative_to(root).as_posix()
        return _git(root, ["log", "-n", "50", "--format=%h %s", "--", relative])
    except (OSError, ValueError, RuntimeError) as exc:
        return _error("git_error", str(exc))


def git_diff(rev: str, *, workspace: str | Path) -> dict:
    """Compare the workspace with the given Git revision."""
    if not _REVISION.fullmatch(rev) or ".." in rev or "//" in rev:
        return _error("invalid_revision", "Expected a commit hash or a ref with optional ancestry")
    try:
        return _git(_root(workspace), ["diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules", rev, "--"])
    except (OSError, ValueError, RuntimeError) as exc:
        return _error("git_error", str(exc))


_SOURCE_TOKEN = re.compile(
    r"//[^\r\n]*|/\*[\s\S]*?(?:\*/|\Z)|\"(?:\\[\s\S]|[^\"\\\r\n])*\"?|'(?:\\[\s\S]|[^'\\\r\n])*'?"
    r"|\bpragma\b|\bsolidity\b|\bimport\b|;"
)
_CONSTRAINT = re.compile(r"(\^|~|>=|<=|>|<|=)?\s*v?(\d+|[xX*])(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?")


def directives(text: str):
    tokens = [
        token for token in _SOURCE_TOKEN.finditer(text)
        if not token.group().startswith(("//", "/*"))
    ]
    kind = None
    start = 0
    imported = None
    for index, token in enumerate(tokens):
        word = token.group()
        if word == "pragma" and index + 1 < len(tokens) and tokens[index + 1].group() == "solidity":
            kind, start = "pragma", tokens[index + 1].end()
        elif word == "import":
            kind, imported = "import", None
        elif kind == "import" and word.startswith(("\"", "'")):
            imported = word[1:-1]
        elif word == ";":
            if kind == "pragma":
                value = re.sub(r"//[^\r\n]*|/\*[\s\S]*?\*/", " ", text[start:token.start()])
                yield kind, value.strip()
            elif kind == "import" and imported is not None:
                yield kind, imported
            kind = None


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
            compiler = scratch / "solc.exe"
            shutil.copyfile(binary, compiler)
            for dll in binary.parent.glob("*.dll"):
                shutil.copyfile(dll, scratch / dll.name)
            return compiler
    return None


def _download_compiler(specs: list[str], scratch: Path) -> Path | None:
    """Fetch the newest official release that fits. solc-select checks its checksum."""
    if not specs:
        return None
    staged = scratch / "download"
    staged.mkdir()
    kept = solc_select.ARTIFACTS_DIR
    # Built aside and renamed: a cut-off download must not be taken for a compiler next time.
    solc_select.ARTIFACTS_DIR = staged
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


def _stage_slither(root: Path, file: Path, project: Path) -> list[str]:
    pending, seen, specs = [file], set(), []
    while pending:
        source = pending.pop()
        if source in seen:
            continue
        seen.add(source)
        if not source.is_relative_to(root) or source.suffix != ".sol" or not source.is_file():
            raise ValueError(f"import not found: {source.relative_to(root).as_posix() if source.is_relative_to(root) else source.name}. "
                             "Flatten the contract into one file first, for example with `forge flatten`")
        data = source.read_bytes().removeprefix(b"\xef\xbb\xbf")  # solc rejects a byte order mark
        target = project / source.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        # A comment in the audited file must not switch detectors off.
        target.write_bytes(data.replace(b"slither-disable", b"slither-ignored"))
        for kind, value in directives(data.decode("utf-8")):
            if kind == "pragma":
                specs.append(value)
            else:
                pending.append(_import_path(root, source, value))
    return specs


def _detectors(payload: dict) -> list[dict]:
    findings = []
    for detector in (payload.get("results") or {}).get("detectors", []):
        elements = detector.get("elements", [])
        function = next((item for item in elements if item.get("type") == "function"), None)
        main = function or (elements[0] if elements else {})
        parent = (main.get("type_specific_fields") or {}).get("parent") or {}
        if function is None and parent.get("type") == "function":
            function = parent
        mapping = main.get("source_mapping") or {}
        filename = mapping.get("filename_relative")
        lines = {
            line for item in elements
            if (item.get("source_mapping") or {}).get("filename_relative") == filename
            for line in (item.get("source_mapping") or {}).get("lines", [])
        }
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
    """Run Slither on a workspace Solidity file and return compact detector results."""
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
            specs = _stage_slither(root, source, project)
            solc = _compiler(specs, scratch) or _download_compiler(specs, scratch)
            if solc is None:
                return _error("compiler_missing", f"No compiler fits and none could be downloaded. Try `uv run solc-select install VERSION`. Pragmas: {', '.join(dict.fromkeys(specs))}")
            target = project / source.relative_to(root)
            result = _process.run(exe, [
                str(target), "--compile-force-framework", "solc", "--solc", str(solc),
                "--json", "-", "--json-types", "detectors", "--fail-none",
            ], project, _environment(scratch))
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
            return {"ok": True, "findings": _detectors(payload)}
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
