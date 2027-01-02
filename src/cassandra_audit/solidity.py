"""Source lines and function body spans shared by the auditor and benchmark."""

import re
from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass

_NEWLINE = re.compile(r"\r\n?|\n")
# Contracts are untrusted: every pattern here must take linear time, so an unclosed string ends with its line.
_NON_CODE = re.compile(r"""//[^\n]*|/\*.*?(?:\*/|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?""", re.S)
_FILE_TOKEN = re.compile(r""""(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|\.{3,}|…|[\w$]+|\S""")
_IDENTIFIER = r"[A-Za-z_$][\w$]*"
_STRUCTURE = re.compile(
    rf"(?<![\w$])(?:(?:abstract\s+)?(?:contract|library|interface)\s+(?P<contract>{_IDENTIFIER})"
    rf"|function\b\s*+(?P<function>{_IDENTIFIER})?\s*(?=\()"
    rf"|modifier\s+(?P<modifier>{_IDENTIFIER})"
    r"|(?P<special>constructor|fallback|receive)\s*(?=\())"
    r"|[{}();=]"
)
_NON_STATE = re.compile(
    rf"(?:using|event|error|type|modifier|constructor|fallback|receive)\b|function\s+{_IDENTIFIER}\s*\("
)
_FUNCTION_VARIABLE = re.compile(
    rf"\s(?!(?:external|internal|pure|view|payable|virtual|override)\s*$){_IDENTIFIER}\s*$"
)
_EFFECT_BOUNDARY = re.compile(r"\{\s*[\w$]+\s*:[^{};]*\}(?=\s*\()|[();{}]")
_CONTROL = re.compile(r"\s*(?:else\s+)?(if|for|while)\s*\(")
_STATEMENT_START = re.compile(r"\s*(?:(?:else|do)\b\s*)?")
_WRITE = re.compile(r"<<=|>>=|(?<![=!<>])=(?!=|>)|\+\+|--|^delete\s+")
_CALL = re.compile(rf"(?<![\w$]){_IDENTIFIER}\s*(?:\{{[^{{}};]*\}}\s*)?\(")
STATE_AND_INHERITANCE = "state and inheritance"


@dataclass
class Body:
    contract: str
    name: str
    first: int
    last: int
    lines: list[int]
    text: str  # between the braces, comments included
    declaration: str = ""


def split_source_lines(source: str) -> list[str]:
    """Split Solidity source on CRLF, CR or LF."""
    lines = _NEWLINE.split(source)
    if not lines[-1]:
        lines.pop()
    return lines


def numbered(source: str) -> str:
    return "\n".join(f"{i}: {line}" for i, line in enumerate(split_source_lines(source), 1))


def strip_comments(source: str) -> str:
    """Line breaks inside a comment stay, so line numbers do not move."""
    return _NON_CODE.sub(lambda m: m[0] if m[0][0] in "\"'" else " " + "\n" * m[0].count("\n"), source)


def _code(text: str) -> str:
    """One token per line, so a match cannot start or end inside a word."""
    return "\n" + "".join(m[0] + "\n" for m in _FILE_TOKEN.finditer(strip_comments(text)))


def _mask(match: re.Match) -> str:
    text = match[0]
    blank = re.sub(r"[^\n]", " ", text)
    # Keep a marker for string literals on lines that otherwise have no code.
    return "~" + blank[1:] if text.startswith(("'", '"')) else blank


def _tokens(code: str) -> Iterator[re.Match]:
    parentheses = 0
    for token in _STRUCTURE.finditer(code):
        if token[0] == "(":
            parentheses += 1
        elif token[0] == ")":
            parentheses = max(parentheses - 1, 0)  # a stray one must not hide the rest of the file
        elif not parentheses:
            yield token


def state_variables(source: str) -> dict[str, list[str]]:
    """Collect state declarations by contract."""
    source = "\n".join(split_source_lines(source))
    declarations: dict[str, list[str]] = {}
    for contract, start, end, is_header in _state_spans(_NON_CODE.sub(_mask, source)):
        items = declarations.setdefault(contract, [])
        if not is_header:
            items.append(source[start:end].strip())
    return declarations


def contract_evidence(source: str, *, per_span: bool = False) -> list[tuple[str, list[int]]]:
    """Return evidence lines per contract, or per declaration and inherited header."""
    code = _NON_CODE.sub(_mask, "\n".join(split_source_lines(source)))
    newlines = [m.start() for m in re.finditer("\n", code)]
    contracts: dict[str, list[int]] = {}
    headers: dict[str, list[int]] = {}
    spans = []
    for contract, start, end, is_header in _state_spans(code):
        name = f"{contract}.{STATE_AND_INHERITANCE}"
        first = bisect_left(newlines, start) + 1
        eligible = [n for n, line in enumerate(split_source_lines(code[start:end]), first) if line.strip()]
        if per_span:
            spans.append((name, eligible))
            continue
        lines = contracts.setdefault(name, [])
        target = headers.setdefault(name, []) if is_header else lines
        target.extend(eligible)
    return spans if per_span else [(name, lines or headers[name]) for name, lines in contracts.items()]


def _state_spans(code: str) -> Iterator[tuple[str, int, int, bool]]:
    depth = start = 0
    header = None
    contract = ""
    block = initializer = False
    for token in _tokens(code):
        match token[0]:
            case "{":
                if depth == 0 and header is not None:
                    contract = header["contract"]
                    if re.match(r"\s+is\s+\S", code[header.end():token.start()]):
                        yield contract, header.start(), token.start(), True
                    start = token.end()
                    header = None
                elif depth == 1:
                    block = not initializer and not re.match(r"\s*using\b", code[start:token.start()])
                depth += 1
            case "}":
                depth -= 1
                if depth == 1 and block:
                    start = token.end()
                if depth == 0:
                    contract = ""
            case "=" if depth == 1:
                initializer = True
            case ";" if depth == 1 and contract:
                statement = code[start:token.start()].strip()
                if statement and not _NON_STATE.match(statement):
                    if not re.match(r"function\s*\(", statement) or _FUNCTION_VARIABLE.search(
                            statement.split("=", 1)[0]):
                        yield contract, start, token.end(), False
                start = token.end()
                initializer = False
            case _ if depth == 0 and token["contract"]:
                header = token


def function_spans(source: str) -> Iterator[Body]:
    """Scan Solidity declarations and balanced bodies, preserving source line numbers."""
    source = "\n".join(split_source_lines(source))
    code = _NON_CODE.sub(_mask, source)  # same length, so offsets fit both
    newlines = [m.start() for m in re.finditer("\n", code)]
    contract = ""
    depth = 0
    declaration = None
    body = None
    for token in _tokens(code):
        match token[0]:
            case ";" | "=":
                declaration = None
            case "{":
                if declaration is not None:
                    if declaration["contract"]:
                        contract = declaration["contract"]
                    else:
                        name = declaration["function"] or declaration["modifier"] or declaration["special"] or "fallback"
                        if declaration["function"] == contract:
                            name = "constructor"
                        body = (name, declaration.start(), token.end(), depth)
                declaration = None
                depth += 1
            case "}":
                depth -= 1
                if body is not None and depth == body[3]:
                    name, header, start, _ = body
                    first = bisect_left(newlines, header) + 1
                    last = bisect_left(newlines, token.start()) + 1
                    opening = bisect_left(newlines, start) + 1
                    lines = [n for n, line in enumerate(split_source_lines(code[start:token.start()]), opening)
                             if line.replace("{", "").replace("}", "").strip()]
                    yield Body(contract, name, first, last, lines or list(range(first, opening + 1)),
                               source[start:token.start()], source[header:start - 1].strip())
                    body = None
                if depth == 0:
                    contract = ""
            case _ if depth == (1 if contract else 0):
                declaration = token


def source_effects(bodies: list[Body]) -> Iterator[dict]:
    """Find clear statement spans when Slither cannot supply effects."""
    for body in bodies:
        code = _NON_CODE.sub(_mask, body.text)
        newlines = [m.start() for m in re.finditer("\n", code)]
        opening = body.last - len(newlines)
        start = parentheses = assembly = 0
        for token in _EFFECT_BOUNDARY.finditer(code):
            end = token.end()
            char = token[0]
            kind = None
            if assembly:
                assembly += (char == "{") - (char == "}")
                start = end
                continue
            if char == "(":
                parentheses += 1
            elif char == ")":
                parentheses = max(parentheses - 1, 0)
                if not parentheses and (control := _CONTROL.match(code, start, end)):
                    if control[1] == "if":
                        start = control.start(1)
                        kind = "guard"
                    else:
                        start = end
            elif not parentheses and char in ("{", "}"):
                if char == "{" and re.match(r"assembly\b", code[start:end].lstrip()):
                    assembly = 1
                start = end
            elif not parentheses and char == ";":
                start = _STATEMENT_START.match(code, start, end).end()
                statement = code[start:end]
                if re.match(r"(?:require|assert)\s*\(|revert\b", statement):
                    kind = "guard"
                elif re.match(r"return\b", statement):
                    kind = "return"
                elif _WRITE.search(statement):
                    kind = "write"
                elif not re.match(r"(?:emit|function)\b", statement) and _CALL.search(statement):
                    kind = "call"
                else:
                    start = end
            if kind:
                lines = range(opening + bisect_left(newlines, start), opening + bisect_left(newlines, end - 1) + 1)
                yield {"kind": kind, "lines": list(lines)}
                start = end
