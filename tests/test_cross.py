import json
import re
from pathlib import Path

import pytest

from cassandra_audit.agents import __main__ as agents
from cassandra_audit.agents import cross
from cassandra_audit.agents.graph import UNTRUSTED, proven
from cassandra_audit.llm import Usage
from cassandra_audit.schema import Evidence, Report


def _write(folder, name, source):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return path


@pytest.fixture
def contracts(tmp_path):
    return [
        _write(tmp_path, "A.sol", "contract A {\n    function read(B b) public { b.value(); } // review this\n"
               "    /*\n    b.value();\n    */\n}\n"),
        _write(tmp_path, "src/B.sol", "contract B {\n    function value() public {}\n}\n"),
    ]


def _places():
    return [
        dict(file="src/B.sol", function="value", line=2, quote="function value() public {}"),
        dict(file="A.sol", function="read", line=2, quote="function read(B b) public {b.value();}"),
    ]


def _finding(places):
    return dict(severity="medium", title="Unchecked outcome", explanation="A proceeds after calling B.",
                confidence=0.8, bug_class="other", places=places)


def _complete(monkeypatch, findings=(), pairs=()):
    prompts = []

    def complete(prompt, output):
        prompts.append(prompt)
        return output.model_validate(dict(findings=findings, pairs=pairs)), Usage(input_tokens=31, model="stub")

    monkeypatch.setattr(cross, "complete", complete)
    return prompts


def test_cross_keeps_verified_finding_and_pair(contracts, tmp_path, monkeypatch):
    first, second = _places()
    prompts = _complete(monkeypatch, [_finding([first, second])], [dict(first=first, second=second)])
    report = cross.review(contracts, tmp_path)
    finding, = report.findings
    assert report.target == str(tmp_path)
    assert (finding.contract, finding.function, finding.lines) == ("src/B.sol", "value", [2])
    assert (finding.status, finding.source) == ("unreviewed", "cross")
    assert f"A.sol, read, line 2: {second['quote']}" in finding.explanation
    coverage, = report.coverage
    assert (coverage.surface, coverage.checked) == ("contracts together", True)
    assert [hit.why for hit in coverage.evidence] == ["src/B.sol", "A.sol"]
    assert report.input_tokens == 31 and report.models == ["stub"]
    prompt, = prompts
    assert UNTRUSTED in prompt and "No findings is a valid answer" in prompt
    assert 'File "A.sol":\n<source-' in prompt and 'File "src/B.sol":\n<source-' in prompt
    assert "2:     function read(B b) public { b.value(); } // review this" in prompt


def test_cross_verifies_quotes_from_utf16_sources(contracts, tmp_path, monkeypatch):
    source = contracts[0]
    source.write_bytes(source.read_text(encoding="utf-8").encode("utf-16"))
    first, second = _places()
    _complete(monkeypatch, pairs=[dict(first=first, second=second)])
    report = cross.review(contracts, tmp_path)
    coverage, = report.coverage
    assert coverage.checked
    assert [hit.quote for hit in coverage.evidence] == [first["quote"], second["quote"]]


@pytest.mark.parametrize("problem", ["wrong quote", "same file", "invalid third place", "comment line"])
def test_cross_counts_unproven_findings(contracts, tmp_path, monkeypatch, problem):
    first, second = _places()
    places = [first, second]
    if problem == "same file":
        places[1] = first
    elif problem == "wrong quote":
        places[1] = dict(second, quote="function read() public {}")
    elif problem == "comment line":
        places[1] = dict(second, line=4, quote="b.value();")
    else:
        places.append(dict(second, line=20))
    _complete(monkeypatch, [_finding(places)], [dict(first=first, second=dict(second, line=1))])
    report = cross.review(contracts, tmp_path)
    assert not report.findings and not report.error
    assert all(not c.checked and c.claimed for c in report.coverage)
    assert any(c.reason == "Findings without valid quotes across files: 1" for c in report.coverage)
    assert any("A.sol and src/B.sol" in c.reason for c in report.coverage)


def test_line_quotes_preserve_tokens():
    source = ('contract C {\nfunction f() public {\nreturn "a b";\nreturn x;\n'
              '/* note\ncontinued */ x = 1;\nreturn "unfinished string\n}\n}')
    lines = {"C.sol": cross._quote_lines(source)}
    for line, quote, matches in [
        (3, 'return "ab";', False),
        (4, "returnx;", False),
        (3, 'return"a b" ; // note', True),
        (6, "continued */ x=1;", True),
        (7, 'return "unfinished string', True),
    ]:
        place = cross.Place(file="C.sol", function="C.f", line=line, quote=quote)
        check = Evidence(function="C.f", line=line, quote=quote, why="")
        assert cross._matches(place, lines) is matches
        assert bool(proven([check], source)) is matches


def test_quotes_keep_their_line_after_a_comment_with_cr_only_line_endings():
    assert cross._quote_lines("/* a\rb */\ruint256 x;") == {3: "\nuint256\nx\n;\n"}


def test_import_links_files_but_comments_and_strings_do_not(tmp_path, monkeypatch):
    files = [
        _write(tmp_path, "A.sol", 'import "./src/B.sol" as Lib;\ncontract A {}'),
        _write(tmp_path, "src/B.sol", "contract B {}"),
        _write(tmp_path, "C.sol", 'contract C { string x = "B"; } // A'),
    ]
    prompts = _complete(monkeypatch)
    report = cross.review(files, tmp_path)
    prompt, = prompts
    assert 'File "src/B.sol"' in prompt and 'File "C.sol"' not in prompt
    assert any(not c.checked and "No link" in c.reason and "C.sol" in c.reason for c in report.coverage)
    assert any(not c.checked and not c.claimed and "A.sol and src/B.sol" in c.reason for c in report.coverage)


def test_files_without_links_do_not_call_complete(tmp_path, monkeypatch):
    prompts = _complete(monkeypatch)
    report = cross.review([_write(tmp_path, f"{name}.sol", f"contract {name} {{}}") for name in "AB"], tmp_path)
    assert not prompts and not report.error and "A.sol, B.sol" in report.coverage[0].reason


def test_cross_source_limit_favors_more_connected_pairs(tmp_path, monkeypatch):
    padding = "//" + "x" * 40_000
    sources = {"A": "B b;", "B": "", "X": "Y y;", "Y": "", "Z": "X x; Y y;", "TooLarge": "X x;"}
    files = [
        _write(tmp_path, f"{name}.sol", f"contract {name} {{ {body} }}\n"
               + (padding * 4 if name == "TooLarge" else padding))
        for name, body in sources.items()
    ]
    prompts = _complete(monkeypatch)
    report = cross.review(files, tmp_path)
    prompt, = prompts
    assert sum(len(code) for _, code in re.findall(r"<(source-\w+)>\n(.*?)\n</\1>", prompt, re.S)) <= 150_000
    assert re.findall(r'^File "(.*?)":', prompt, re.M) == ["X.sol", "Y.sol", "Z.sol"]
    omitted, = [c for c in report.coverage if "source limit" in c.reason]
    assert not omitted.checked and "A.sol, B.sol, TooLarge.sol" in omitted.reason


@pytest.mark.parametrize("recovers", [False, True])
def test_cross_retries_once(contracts, tmp_path, monkeypatch, recovers):
    calls = []

    def complete(prompt, output):
        calls.append(prompt)
        if recovers and len(calls) == 2:
            return output(findings=[], pairs=[]), Usage()
        raise RuntimeError("stub timeout")

    monkeypatch.setattr(cross, "complete", complete)
    report = cross.review(contracts, tmp_path)
    assert len(calls) == 2 and calls[0] == calls[1]
    assert report.error == ("" if recovers else "RuntimeError: stub timeout")
    coverage, = report.coverage
    assert not coverage.checked
    assert coverage.reason == ("Pairs not checked: A.sol and src/B.sol" if recovers
                               else "Contracts were not checked together")


def test_fewer_than_two_files_do_not_call_complete(tmp_path, monkeypatch, capsys):
    path = _write(tmp_path, "A.sol", "contract A { function f() public {} }")
    monkeypatch.setattr(cross, "complete", lambda *args: pytest.fail("called complete"))
    monkeypatch.setattr(agents, "audit", lambda path, chaos: Report(target=str(path)))
    assert not cross.review([], tmp_path).coverage
    assert not cross.review([path], tmp_path).coverage
    assert agents.main([str(tmp_path), "--yes"]) == 0
    assert "Contracts together" not in capsys.readouterr().out
    assert agents.main([str(path)]) == 0
    assert "Contracts together" not in capsys.readouterr().out


def test_cross_sarif_uses_first_place_file(contracts, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    audited = []

    def audit(path, chaos):
        audited.append(path)
        return Report(target=str(path))

    monkeypatch.setattr(agents, "audit", audit)
    first, second = _places()

    def complete(prompt, output):
        assert audited == contracts
        return output.model_validate(dict(findings=[_finding([first, second])], pairs=[])), Usage()

    monkeypatch.setattr(cross, "complete", complete)
    assert agents.main([str(tmp_path), "--yes", "--json", "--sarif", "out.sarif"]) == 0
    reports = json.loads(capsys.readouterr().out)
    assert reports[-1]["target"] == str(tmp_path) and reports[-1]["findings"][0]["source"] == "cross"
    result, = json.loads(Path("out.sarif").read_text(encoding="utf-8"))["runs"][0]["results"]
    assert result["locations"][0]["physicalLocation"] == {
        "artifactLocation": {"uri": "src/B.sol"}, "region": {"startLine": 2, "endLine": 2},
    }
    assert "A.sol, read, line 2" in result["message"]["text"]
