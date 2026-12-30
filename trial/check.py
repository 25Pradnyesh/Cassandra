"""Fail the job if the published action diverges from the trial expectations."""

import json
import os
import sys
from pathlib import Path

from fake_api import TITLE


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(case, outcome, sarif, requests):
    expected = "success" if case == "spaces" else "failure"
    require(outcome == expected, f"Expected action outcome {expected}, got {outcome}")
    require(sarif, "The action did not provide a SARIF path")
    raw = Path(sarif).read_text(encoding="utf-8")
    report = json.loads(raw)
    key = os.environ["TRIAL_KEY"]
    require(key not in raw and key not in json.dumps(report), "Fake API key leaked into SARIF")
    stats = json.loads(Path(requests).read_text(encoding="utf-8"))
    require(stats["invalid"] == 0, "The stand-in rejected an endpoint, Bearer header or model")
    run, = report["runs"]
    invocation, = run["invocations"]
    messages = [n["message"]["text"] for n in invocation["toolExecutionNotifications"]]

    def findings(title, path):
        return [result for result in run["results"]
                if result["message"]["text"].splitlines()[0] == title
                and result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == path]

    if case == "no-functions":
        require(stats["count"] == 0, f"Expected zero model requests, got {stats['count']}")
        require(not invocation["executionSuccessful"] and "no functions found" in messages,
                "Expected the audit to fail because no functions were found")
        require(findings("Slither: shadowing-state", "trial/Shadow.sol"),
                "Missing Slither shadowing-state result for trial/Shadow.sol")
    else:
        require(invocation["executionSuccessful"], "The audit itself failed")
        if case == "treasury":
            require(stats["rate_limited"] == 1 and stats["retried"],
                    "The stand-in did not see a retry of the request it rate-limited")
            require(any(result["ruleId"] == "reentrancy" and result["level"] == "error"
                        and "Status: unreviewed" not in result["message"]["text"]
                        and loc["logicalLocations"][0]["fullyQualifiedName"] == "Treasury.withdraw"
                        and loc["physicalLocation"]["region"] == {"startLine": 26, "endLine": 28}
                        for result in findings(TITLE, "examples/Treasury.sol")
                        for loc in result["locations"]),
                    "Missing the judge-approved high reentrancy finding at Treasury.withdraw lines 26–28")
            require(not any(m.startswith("Unchecked surface: reentrancy\n")
                            and "Treasury.withdraw" in m.splitlines()[1].removeprefix("Functions: ").split(", ")
                            for m in messages), "The reentrancy agent did not prove coverage of Treasury.withdraw")
        else:
            require(stats["count"] > 0, "The stand-in received no model requests")
            require(not any(m.splitlines()[0] == "Unchecked surface: slither" for m in messages),
                    "The report lists Slither as not checked")
            require(findings("Slither: tx-origin", "trial/spaces/Origin.sol"),
                    "Missing Slither tx-origin result for trial/spaces/Origin.sol")


if __name__ == "__main__":
    try:
        check(*sys.argv[1:])
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        sys.exit(f"{sys.argv[1]}: {error}")
    print(f"{sys.argv[1]}: trial expectations matched")
