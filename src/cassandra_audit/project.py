"""Find Solidity audit targets and resolve imports within a project.

The project is untrusted: imports must resolve to `.sol` files under its root.
"""

import codecs
import contextlib
import json
import os
import posixpath
import re
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from cassandra_audit.solidity import _NON_CODE, _mask, _state_spans, function_spans, strip_comments

ROOT_MARKS = ("foundry.toml", "remappings.txt", "hardhat.config.js", "hardhat.config.ts", "hardhat.config.cjs",
              "truffle-config.js", "package.json", ".git")
DEPENDENCIES = {"node_modules", "lib", "libs", "dependencies"}
TEST_FOLDERS = {"test", "tests", "script", "scripts", "mock", "mocks"}
MAX_FILES, MAX_BYTES = 400, 1_000_000
SOURCE_TOKEN = re.compile(
    r"//[^\r\n]*|/\*[\s\S]*?(?:\*/|\Z)|\"(?:\\[\s\S]|[^\"\\\r\n])*\"?|'(?:\\[\s\S]|[^'\\\r\n])*'?"
    r"|\bpragma\b|\bsolidity\b|\bimport\b|;"
)


def directives(text: str):
    tokens = [
        token for token in SOURCE_TOKEN.finditer(text)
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


@dataclass
class Project:
    root: Path
    files: dict[Path, bytes] = field(default_factory=dict)  # the contract first, then imports, nearest first
    missing: list[str] = field(default_factory=list)  # import paths that lead to no file in the project
    remaps: list[str] = field(default_factory=list)  # one exact solc remapping per import that needs it


def find_root(file: Path) -> Path:
    file = Path(file).resolve()
    return next((folder for folder in file.parents if any((folder / mark).exists() for mark in ROOT_MARKS)), file.parent)


def decode(data: bytes, errors: str = "strict") -> str:
    """Windows PowerShell writes UTF-16 for `command > file`."""
    encoding = "utf-16" if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else "utf-8-sig"
    return data.decode(encoding, errors)


def audit_files(folder: Path) -> tuple[list[Path], Counter[str]]:
    """The project's own contracts, and how much was left out for which reason."""
    files, skipped = [], Counter()
    for here, folders, names in os.walk(folder):  # does not follow links
        here = Path(here)
        top = here == folder or any(mark in names or mark in folders for mark in ROOT_MARKS)
        for name in list(folders):
            reason = ("links" if (here / name).is_symlink() or (here / name).is_junction()
                      else "hidden folders" if name.startswith(".")
                      # `src/lib` is the project's own code, `lib` next to `foundry.toml` is not.
                      else "dependency folders" if name == "node_modules" or top and name in DEPENDENCIES
                      else "build folders" if top and name in ("out", "artifacts", "cache")
                      else "test, script and mock folders" if name in TEST_FOLDERS else "")
            if reason:
                skipped[reason] += 1
                folders.remove(name)
        for path in (here / name for name in names if name.endswith(".sol")):
            reason = ("links" if path.is_symlink()
                      else "special files" if not path.is_file()  # reading a pipe would never end
                      else "test and script files" if path.name.endswith((".t.sol", ".s.sol"))
                      else "files that are too large" if path.stat().st_size > MAX_BYTES
                      else "files without function bodies"
                      if not any(function_spans(decode(path.read_bytes(), "replace"))) else "")
            if reason:
                skipped[reason] += 1
            else:
                files.append(path)
    return sorted(files, key=Path.as_posix), skipped  # the same order on Windows and Linux


def _settings(path: Path) -> str:
    """A settings file, or nothing: a link could lead out of the project, and a pipe would never end."""
    if path.resolve() != path or not path.is_file() or path.stat().st_size > MAX_BYTES:
        return ""
    return decode(path.read_bytes())


def _config(folder: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Remappings, longest prefix first, and library folders set in a folder's Foundry files."""
    lines, libs = [], ["lib", "node_modules", "dependencies"]
    with contextlib.suppress(OSError, UnicodeDecodeError):
        lines += _settings(folder / "remappings.txt").splitlines()
    with contextlib.suppress(OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError):
        config = tomllib.loads(_settings(folder / "foundry.toml"))
        profile = config.get("profile")
        profile = profile.get("default") if isinstance(profile, dict) else None
        for table in (config, profile):
            if isinstance(table, dict):
                for key, target in (("remappings", lines), ("libs", libs)):
                    if isinstance(value := table.get(key), list):
                        target += [v for v in value if isinstance(v, str)]
    pairs = [line.strip().partition("=") for line in lines if "=" in line and not line.lstrip().startswith("#")]
    # `context:prefix=target` is read without its context, which only matters with two versions of one library.
    remaps = {}
    for prefix, _, target in pairs:
        prefix, target = prefix.rpartition(":")[2], target.strip()
        # Foundry reads `@a/=src` as `@a/=src/`.
        remaps[prefix] = target + "/" if target and prefix.endswith("/") and not target.endswith("/") else target
    return sorted(((p, t) for p, t in remaps.items() if p), key=lambda pair: -len(pair[0])), list(dict.fromkeys(libs))


class _Resolver:
    def __init__(self, root: Path):
        self.root, self.configs = root, {}

    def _file(self, path: Path) -> Path | None:
        try:
            if not Path(os.path.abspath(path)).is_relative_to(self.root):
                return None
            real = path.resolve(strict=True)
            # Windows can have separate directories whose names differ only in case.
            if real.parts[:len(self.root.parts)] != self.root.parts:
                return None
            return real if real.suffix == ".sol" and real.is_file() else None
        except (OSError, RuntimeError, ValueError):
            return None

    def _candidates(self, source: Path, value: str):
        if value.startswith(("./", "../")):
            yield source.parent / value
            return
        # The project's own settings win, then those of the library the importing file is in.
        folders = dict.fromkeys([self.root, *(p for p in source.parents if p.is_relative_to(self.root))])
        for folder in folders:
            if folder not in self.configs:
                self.configs[folder] = _config(folder)
            remaps, _ = self.configs[folder]
            for prefix, target in remaps:
                if value.startswith(prefix):
                    yield folder / (target + value[len(prefix):])
                    return
        # A pnpm package finds its siblings before the project's libraries.
        for parent in source.parents:
            if parent == self.root:
                break
            if parent.name == "node_modules":
                yield parent / value
        package, _, rest = value.partition("/")
        for folder in folders:
            yield folder / value
            for lib in self.configs[folder][1]:
                yield folder / lib / value
                yield folder / lib / package / "src" / rest
                yield folder / lib / package / "contracts" / rest

    def find(self, source: Path, value: str) -> Path | None:
        if not value or value.startswith("/") or ":" in value or "\\" in value or "\0" in value:
            return None
        return next((found for c in self._candidates(source, value) if (found := self._file(c))), None)


def load(file: Path, root: Path | None = None) -> Project:
    """Read a contract and everything it imports, directly or not."""
    file = Path(file).resolve()
    if root:
        return _load(file, Path(root).resolve())
    project = _load(file, find_root(file))
    # A repository with several packages may keep their libraries in an outer folder. Never look outside the repository.
    outer = [project.root, *project.root.parents]
    repository = next((i for i, folder in enumerate(outer) if (folder / ".git").exists()), 0)
    for folder in outer[1:repository + 1]:
        if project.missing and find_root(folder / file.name) == folder:
            wider = _load(file, folder)
            if len(wider.missing) < len(project.missing):
                project = wider
    return project


def _load(file: Path, root: Path) -> Project:
    if not file.is_relative_to(root):
        raise ValueError("Contract is outside the project root")
    resolver, project = _Resolver(root), Project(root)
    queue, targets = [file], {}
    for source in queue:  # grows while it runs: nearest imports come first
        data = source.read_bytes()
        if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            data = decode(data, "replace").encode("utf-8")
        else:
            data = data.removeprefix(codecs.BOM_UTF8)  # solc rejects a byte order mark
        project.files[source] = data
        source_name = source.relative_to(root).as_posix()
        for kind, value in directives(data.decode("utf-8", "replace")):
            if kind != "import":
                continue
            found = resolver.find(source, value)
            if found is None or found.stat().st_size > MAX_BYTES or (found not in queue and len(queue) >= MAX_FILES):
                project.missing.append(value)
                continue
            if found not in queue:
                queue.append(found)
            name = value
            if value.startswith(("./", "../")):
                # solc applies remappings after resolving relative imports against the source name.
                name = posixpath.normpath(posixpath.join(posixpath.dirname(source_name), value))
            targets.setdefault(name, {})[source_name] = found.relative_to(root).as_posix()
    for value, found in targets.items():
        contextual = len(set(found.values())) > 1
        for source, name in found.items() if contextual else [next(iter(found.items()))]:
            if name != value:
                context = source + ":" if contextual else ""
                project.remaps.append(f"{context}{value}={name}")
    project.missing = list(dict.fromkeys(project.missing))
    return project


def background(project: Project, budget: int = 40_000) -> tuple[str, list[str], list[str]]:
    """Imported code for the agents, comments removed: (text, files shown, files left out for length).
    """
    names = {path: path.relative_to(project.root).as_posix() for path in list(project.files)[1:]}
    libraries = {path for path, name in names.items()
                 if name.split("/")[0] in DEPENDENCIES or "node_modules/" in name}
    order = sorted(names, key=libraries.__contains__)
    sources = {path: "\n".join(line.rstrip() for line in strip_comments(data.decode("utf-8", "replace")).splitlines()
                              if line.strip()) for path, data in project.files.items()}
    shortened = set()
    if sum(len(sources[path]) for path in order) > budget:
        root = next(iter(sources))
        by_name = {name: path for path, name in names.items()}
        remaps = dict(item.split("=", 1) for item in project.remaps)
        imports = {}
        for path, code in sources.items():
            source = path.relative_to(project.root).as_posix()
            imports[path] = set()
            for kind, value in directives(code):
                if kind == "import":
                    if value.startswith(("./", "../")):
                        value = posixpath.normpath(posixpath.join(posixpath.dirname(source), value))
                    value = remaps.get(f"{source}:{value}", remaps.get(value, value))
                    if value in by_name:
                        imports[path].add(by_name[value])
        folders = _config(project.root)[1]
        libraries.update(path for path in names if any(path.is_relative_to(project.root / lib) for lib in folders))
        order = sorted(names, key=lambda path: 0 if path in imports[root] else 2 if path in libraries else 1)
        shortened = _shorten_imports(sources, root, imports)
    parts, shown, left_out = [], [], []
    for path in order:
        code = sources[path]
        if len(code) > budget:
            left_out.append(names[path])
            continue
        budget -= len(code)
        shown.append(names[path] + (" (unused functions left out)" if path in shortened else ""))
        parts.append(f"File {json.dumps(names[path])}:\n{code}")
    return "\n\n".join(parts), shown, left_out


def _shorten_imports(sources: dict[Path, str], root: Path, imports: dict[Path, set[Path]]) -> set[Path]:
    masked = {path: _NON_CODE.sub(_mask, code) for path, code in sources.items()}
    words = re.compile(r"[\w$]+")
    bases, inherited = {}, set()
    for path, code in masked.items():
        aliases = {alias: name for symbols in re.findall(r"\bimport\s*\{([^}]*)\}", code)
                   for name, alias in re.findall(r"([\w$]+)\s+as\s+([\w$]+)", symbols)}
        for contract, start, end, header in _state_spans(code):
            if header:
                names = words.findall(re.split(r"\bis\b", code[start:end], maxsplit=1)[1])
                parents = {aliases.get(name, name) for name in names}
                bases.setdefault(contract, set()).update(parents)
                if path == root:
                    inherited.update(parents)
    pending = list(inherited)
    for name in pending:
        parents = bases.get(name, set()) - inherited
        inherited.update(parents)
        pending.extend(parents)

    bodies, references, used = {}, {}, {}
    audited = set(words.findall(masked[root]))
    for path, code in masked.items():
        if path == root:
            continue
        offsets = [0, *(match.end() for match in re.finditer("\n", code))]
        spans, outside, own, end = [], [], [], 0
        for body in function_spans(sources[path]):
            # Locate the opening brace after the declaration, including on shared lines.
            declaration = re.escape(_NON_CODE.sub(_mask, body.declaration))
            match = re.compile(r"(?<![\w$])" + declaration + r"\s*\{").search(
                code, max(end, offsets[body.first - 1]))
            start = match.end()
            outside.append(code[end:start])
            own.append(code[end:match.start()])
            end = start + len(body.text)
            spans.append((body, start, end))
        bodies[path] = spans
        references[path] = set(words.findall(" ".join([*outside, code[end:]])))
        used[path] = audited | set(words.findall(" ".join([*own, code[end:]])))

    kept = {path: set() for path in bodies}
    pending = list(bodies)
    while pending:
        path = pending.pop()
        for index, (body, start, end) in enumerate(bodies[path]):
            if index not in kept[path] and (body.contract in inherited or body.name in used[path]):
                kept[path].add(index)
                found = set(words.findall(masked[path][start:end] + " " + _NON_CODE.sub(_mask, body.declaration)))
                if found - used[path]:
                    used[path].update(found)
                    pending.append(path)
                references[path].update(found)
        for imported in imports[path]:
            if references[path] - used[imported]:
                used[imported].update(references[path])
                pending.append(imported)

    shortened = set()
    for path, spans in bodies.items():
        chunks, cursor = [], 0
        for index, (_, start, end) in enumerate(spans):
            if index not in kept[path]:
                chunks.extend((sources[path][cursor:start], " /* body left out */ "))
                cursor = end
        if chunks:
            sources[path] = "".join([*chunks, sources[path][cursor:]])
            shortened.add(path)
    return shortened
