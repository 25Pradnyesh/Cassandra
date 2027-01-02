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


def test_live_file_and_path_use_the_most_recent_input():
    page = read("components/LiveAudit.tsx")
    choose = page.split("const choose =", 1)[1].split("const openReport =", 1)[0]
    assert choose.index("if (text === null)") < choose.index("setPath('')")
    assert "choose(e.dataTransfer.files[0])" in page and "choose(e.target.files?.[0])" in page
    assert "onChange={(e) => setPath(e.target.value)}" in page
    assert "file ? startJob('/api/file-audits', { path: file }) : startJob('/api/audits', { filename: name, source })" in page


def test_report_headline_counts_low_severity_bugs():
    summary = read("components/ReportPage.tsx").split("function Summary(", 1)[1].split("function FunctionList(", 1)[0]
    assert "report.findings.filter((f) => !isRejected(f))" in summary
    assert "kept.filter(isNote).length" in summary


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
