import pytest
from pydantic import BaseModel

from cassandra_audit.llm import complete


class Answer(BaseModel):
    bug_class: str


@pytest.mark.live
def test_structured_answer():
    answer, usage = complete(
        "One word for a bug where an external call happens before the balance update.", Answer)
    assert "reentran" in answer.bug_class.lower()
    assert usage.output_tokens > 0
