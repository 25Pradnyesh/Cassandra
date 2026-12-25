"""Types shared by every module. Changing one affects all of them."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class BugClass(StrEnum):
    REENTRANCY = "reentrancy"
    ACCESS_CONTROL = "access_control"
    ARITHMETIC = "arithmetic"
    UNCHECKED_CALLS = "unchecked_low_level_calls"
    DENIAL_OF_SERVICE = "denial_of_service"
    BAD_RANDOMNESS = "bad_randomness"
    FRONT_RUNNING = "front_running"
    TIME_MANIPULATION = "time_manipulation"
    SHORT_ADDRESSES = "short_addresses"
    PRICE_ORACLE = "price_oracle"
    ACCOUNTING = "accounting"  # the contract's own money rules are wrong
    OTHER = "other"


Severity = Literal["high", "medium", "low"]  # the website groups findings by these


class Finding(BaseModel):
    contract: str
    function: str
    lines: list[int] = []
    bug_class: BugClass
    severity: Severity
    title: str
    explanation: str
    source: str  # worker or tool that raised it
    confidence: float = Field(ge=0, le=1)
    references: list[str] = []  # ids of similar past bugs from cassandra_audit.rag
    status: str = "unconfirmed"  # or note (true, but no attacker gains), rejected, unreviewed (no verdict), confirmed (exploit ran)
    poc_path: str | None = None


class Evidence(BaseModel):
    function: str
    line: int
    quote: str
    why: str


class Coverage(BaseModel):
    surface: str  # e.g. "reentrancy"
    checked: bool
    claimed: bool = False  # the agent said it checked these, but its quotes are not in the file
    evidence: list[Evidence] = []
    functions: list[str] = []
    reason: str = ""  # why it was not checked


class Report(BaseModel):
    target: str
    findings: list[Finding] = []
    coverage: list[Coverage] = []
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    error: str = ""
    models: list[str] = []  # every model that wrote a part of it
