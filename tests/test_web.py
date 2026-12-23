"""The website repeats a few words and class names from the engine. These must not drift apart."""

import json
import re
from pathlib import Path
from typing import get_args

import pytest

from cassandra_audit import claims
from cassandra_audit.schema import BugClass, Report, Severity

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
