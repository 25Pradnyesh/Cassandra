"""The website repeats a few words and class names from the engine. These must not drift apart."""

import json
import re
from pathlib import Path
from typing import get_args

import pytest

from cassandra_audit import claims
from cassandra_audit.agents import graph
from cassandra_audit.agents.graph import proven
from cassandra_audit.schema import BugClass, Evidence, Report, Severity
from cassandra_audit.solidity import Body

FIXTURES = Path(__file__).parent / "fixtures"
WEB = Path(__file__).parents[1] / "web"


def read(name: str) -> str:
    return (WEB / "src" / name).read_text(encoding="utf-8")


def test_site_knows_every_bug_class():
    block = re.search(r"BUG_CLASSES[^{]*\{(.*?)\n\}", read("lib/matrix.ts"), re.S)[1]
    assert set(re.findall(r"^\s*(\w+):", block, re.M)) == set(BugClass)


def test_check_page_uses_the_engines_words():
    page = read("components/CheckPage.tsx")
    for words in (claims.ASK, claims.Verdict.VERIFIED, claims.Verdict.ELSEWHERE, claims.Verdict.NOT_IN_FILE,
                  claims.Verdict.NO_FUNCTION):
        assert f"'{words}'" in page


def test_report_page_groups_every_severity():
    page = read("components/ReportPage.tsx").lower()
    assert all(s in page for s in get_args(Severity))


@pytest.mark.parametrize("name", ["healthy", "broken"])
def test_saved_reports_still_fit_the_schema(name):
    sample = json.loads((WEB / "public" / "samples" / f"{name}.json").read_text(encoding="utf-8"))
    assert Report.model_validate(sample["report"]).coverage


@pytest.mark.parametrize("case", json.loads((FIXTURES / "quotes.json").read_text(encoding="utf-8")))
def test_quote_matching_agrees_with_engine(case, monkeypatch):
    source = "contract A {\nfunction f() public {\n" + case["line"] + "\n}\n}"
    monkeypatch.setattr(graph, "function_spans", lambda _source: [Body("A", "f", 2, 4, [3], case["line"])])
    result = proven([Evidence(function="A.f", line=3, quote=case["quote"], why="")], source)
    assert bool(result) is case["matches"]
