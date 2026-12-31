"""Convert an audit Report to SARIF 2.1.0."""

from urllib.parse import quote

from cassandra_audit.schema import BugClass, Coverage, Finding, Report
from cassandra_audit.solidity import STATE_AND_INHERITANCE

_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
_LEVEL_BY_SEVERITY = {"high": "error", "medium": "warning", "low": "note"}


def _line_region(lines: list[int]) -> dict[str, int] | None:
    positive = sorted({line for line in lines if line > 0})
    if not positive:
        return None
    start = positive[0]
    end = start
    for line in positive[1:]:
        if line == end + 1:
            end = line
        else:
            break
    return {"startLine": start, "endLine": end}


def _finding_level(finding: Finding) -> str:
    if finding.status == "note":
        return "note"
    return _LEVEL_BY_SEVERITY[finding.severity]


def _finding_message(finding: Finding) -> str:
    text = f"{finding.title}\n\n{finding.explanation}"
    if finding.status == "unreviewed":
        return f"{text}\n\nStatus: unreviewed"
    return text


def _rule_descriptor(bug_class: BugClass) -> dict:
    label = bug_class.value.replace("_", " ").capitalize()
    return {"id": bug_class.value, "shortDescription": {"text": label}}


def _coverage_notification(coverage: Coverage) -> dict:
    parts = [f"Unchecked surface: {coverage.surface}"]
    if coverage.functions:
        parts.append(f"Functions: {', '.join(coverage.functions)}")
    if coverage.reason:
        parts.append(f"Reason: {coverage.reason}")
    return {"level": "warning", "message": {"text": "\n".join(parts)}}


def _finding_result(finding: Finding, encoded_uri: str, index: int) -> dict:
    physical_location: dict = {"artifactLocation": {"uri": encoded_uri}}
    region = _line_region(finding.lines)
    if region is not None:
        physical_location["region"] = region
    fingerprint = f"{finding.contract}:{finding.function}:{finding.bug_class.value}:{index}"
    return {
        "ruleId": finding.bug_class.value,
        "level": _finding_level(finding),
        "message": {"text": _finding_message(finding)},
        "locations": [
            {
                "physicalLocation": physical_location,
                "logicalLocations": [
                    {
                        "name": finding.function,
                        "fullyQualifiedName": f"{finding.contract}.{finding.function}",
                        "kind": "type" if finding.function == STATE_AND_INHERITANCE else "function",
                    }
                ],
            }
        ],
        "partialFingerprints": {"cassandra/v1": fingerprint},
    }


def to_sarif(report: Report, uri: str) -> dict:
    """`uri` is the audited file relative to the repository, with forward slashes: absolute paths would show this computer's folders."""
    encoded_uri = quote(uri)
    kept = [f for f in report.findings if f.status != "rejected"]

    rules_by_id: dict[str, dict] = {}
    counts: dict[tuple[str, str, str], int] = {}
    results: list[dict] = []
    for finding in kept:
        rule_id = finding.bug_class.value
        if rule_id not in rules_by_id:
            rules_by_id[rule_id] = _rule_descriptor(finding.bug_class)
        key = (finding.contract, finding.function, rule_id)
        counts[key] = counts.get(key, 0) + 1
        results.append(_finding_result(finding, encoded_uri, counts[key]))

    notifications = [_coverage_notification(c) for c in report.coverage if not c.checked]
    if report.error:
        notifications.append({"level": "error", "message": {"text": report.error}})

    return {
        "$schema": _SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "Cassandra", "rules": list(rules_by_id.values())}},
                "results": results,
                "invocations": [
                    {
                        "executionSuccessful": not report.error,
                        "toolExecutionNotifications": notifications,
                    }
                ],
            }
        ],
    }
