"""Contracts are untrusted, so no text may keep the parsers busy for long."""

import time

import pytest

from cassandra_audit.claims import _code
from cassandra_audit.mcp_server.tools import directives, satisfies
from cassandra_audit.solidity import contract_evidence, function_spans, state_variables, strip_comments

N = 60_000  # quadratic patterns need minutes for each of these


@pytest.mark.parametrize("text", [
    "contract A{function" + " " * N + "x",
    "contract A{function () external" + " " * N + "x y;}",
    "contract A{function f() public {}}" + '"\\' * (N // 2),
    "contract A{function f() public {}}" + "/* " * (N // 3),
], ids=["function", "function variable", "open quotes", "open comments"])
def test_hostile_text_is_read_quickly(text):
    start = time.perf_counter()
    for read in (function_spans, contract_evidence, strip_comments, directives, _code):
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


def test_source_effects_use_whole_statements_and_ignore_comments_and_strings():
    from cassandra_audit.agents.graph import _proof
    from cassandra_audit.schema import Evidence

    source = """contract C {
    function f(uint x) external returns (uint) {
        // assert(false);
        if (
            x == 0
        ) revert Missing();
        values[x] +=
            1;
        target.call{gas: x}(
            "return fake();"
        );
        return x;
    }
}"""
    checks = [Evidence(function="C.f", line=n, quote=source.splitlines()[n - 1], why="")
              for n in (5, 6, 8, 10, 12)]
    assert _proof(checks[-1:], source, None) == ({}, {"C.f": {4, 5, 6, 7, 8, 9, 10}})
    assert _proof(checks, source, None) == ({"C.f": checks}, {})


def test_contract_evidence_uses_declaration_lines_or_the_inherited_header():
    source = '''contract Settings is Base {
    using {Lib.f} for uint;
    struct Item { uint value; }
    enum Kind { One, Two }
    event Added(uint value);
    error Invalid(uint value);
    // uint ghost;
    function pending() external virtual;
    mapping(address =>
        // comment inside the declaration
        uint256) balances;
    string constant LABEL = "}; contract Fake { uint x;";
    function(uint) external handler;
}
abstract contract Defaults
    is Base(1),
       Other
{
}
contract Empty {}
'''
    assert contract_evidence(source.replace("\n", "\r\n")) == [
        ("Settings.state and inheritance", [9, 11, 12, 13]),
        ("Defaults.state and inheritance", [15, 16, 17]),
    ]
    assert contract_evidence(source, per_span=True) == [
        ("Settings.state and inheritance", [1]),
        ("Settings.state and inheritance", [9, 11]),
        ("Settings.state and inheritance", [12]),
        ("Settings.state and inheritance", [13]),
        ("Defaults.state and inheritance", [15, 16, 17]),
    ]
    assert state_variables(source) == {"Settings": [
        "mapping(address =>\n        // comment inside the declaration\n        uint256) balances;",
        'string constant LABEL = "}; contract Fake { uint x;";',
        "function(uint) external handler;",
    ], "Defaults": []}
