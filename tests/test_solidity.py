"""Contracts are untrusted, so no text may keep the parsers busy for long."""

import time

import pytest

from cassandra_audit.claims import _code
from cassandra_audit.mcp_server.tools import directives, satisfies
from cassandra_audit.solidity import contract_level, function_spans, strip_comments

N = 60_000  # quadratic patterns need minutes for each of these


@pytest.mark.parametrize("text", [
    "contract A{function" + " " * N + "x",
    "contract A{function () external" + " " * N + "x y;}",
    "contract A{function f() public {}}" + '"\\' * (N // 2),
    "contract A{function f() public {}}" + "/* " * (N // 3),
], ids=["function", "function variable", "open quotes", "open comments"])
def test_hostile_text_is_read_quickly(text):
    start = time.perf_counter()
    for read in (function_spans, contract_level, strip_comments, directives, _code):
        list(read(text))
    assert time.perf_counter() - start < 3


def test_a_pragma_full_of_spaces_is_read_quickly():
    start = time.perf_counter()
    assert satisfies((0, 8, 1), "^0.8.0" + " " * N + "<0.9.0")
    with pytest.raises(ValueError):
        satisfies((0, 8, 1), "0.8.0" + " " * N + "- x")
    assert time.perf_counter() - start < 3


def test_an_unclosed_quote_ends_with_its_line():
    assert [b.name for b in function_spans('contract A {\n string s = "open;\n function f() public {}\n}')] == ["f"]


def test_a_stray_bracket_does_not_hide_the_rest():
    assert [b.name for b in function_spans("contract A {\n uint x = 1);\n function f() public {}\n}")] == ["f"]
