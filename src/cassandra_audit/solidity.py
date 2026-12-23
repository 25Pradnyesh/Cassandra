"""Source lines and function body spans shared by the auditor and benchmark."""

import re
from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass

_NEWLINE = re.compile(r"\r\n?|\n")
_NON_CODE = re.compile(r"""//[^\n]*|/\*.*?(?:\*/|$)|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""", re.S)
_IDENTIFIER = r"[A-Za-z_$][\w$]*"
_STRUCTURE = re.compile(
    rf"(?<![\w$])(?:(?:contract|library|interface)\s+(?P<contract>{_IDENTIFIER})"
    rf"|function\b\s*(?P<function>{_IDENTIFIER})?\s*(?=\()"
    rf"|modifier\s+(?P<modifier>{_IDENTIFIER})"
    r"|(?P<special>constructor|fallback|receive)\s*(?=\())"
    r"|[{}();=]"
)


@dataclass
class Body:
    contract: str
    name: str
    first: int
    last: int
    lines: list[int]


def split_source_lines(source: str) -> list[str]:
    """Split Solidity source on CRLF, CR or LF."""
    lines = _NEWLINE.split(source)
    if not lines[-1]:
        lines.pop()
    return lines


def numbered(source: str) -> str:
    return "\n".join(f"{i}: {line}" for i, line in enumerate(split_source_lines(source), 1))


def _mask(match: re.Match) -> str:
    text = match[0]
    blank = re.sub(r"[^\n]", " ", text)
    # Keep a marker for string literals on lines that otherwise have no code.
    return "~" + blank[1:] if text.startswith(("'", '"')) else blank


def function_spans(source: str) -> Iterator[Body]:
    """Scan Solidity declarations and balanced bodies, preserving source line numbers."""
    code = _NON_CODE.sub(_mask, "\n".join(split_source_lines(source)))
    newlines = [m.start() for m in re.finditer("\n", code)]
    contract = ""
    depth = parentheses = 0
    declaration = None
    body = None
    for token in _STRUCTURE.finditer(code):
        match token[0]:
            case "(":
                parentheses += 1
            case ")":
                parentheses -= 1
            case _ if parentheses:
                continue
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
                    yield Body(contract, name, first, last, lines or list(range(first, opening + 1)))
                    body = None
                if depth == 0:
                    contract = ""
            case _ if depth == (1 if contract else 0):
                declaration = token
