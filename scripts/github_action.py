"""Run the audit from the action checkout and report back to GitHub Actions."""

import json
import os
import string
import subprocess
import sys
import sysconfig
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import quote


def contract_path(workspace: Path, value: str) -> Path:
    if not value or value.startswith("-"):
        raise ValueError("contract must be a file path and cannot start with '-'.")
    candidate = workspace / value
    if not Path(os.path.abspath(candidate)).is_relative_to(workspace):
        raise ValueError("contract must stay inside GITHUB_WORKSPACE.")
    path = candidate.resolve()
    if not path.is_relative_to(workspace) or path.suffix != ".sol" or not path.is_file():
        raise ValueError("contract must resolve to a .sol file inside GITHUB_WORKSPACE.")
    return path


def markdown(text: str, key: str) -> str:
    text = " ".join(text.replace(key, "[redacted]").split())
    if len(text) > 300:
        text = text[:297] + "..."
    # Character references keep Markdown, HTML, and autolinks as plain text.
    return "".join(f"&#{ord(char)};" if char in string.punctuation else char for char in text)


def summarize(report: dict, key: str) -> tuple[str, int]:
    findings = Counter(f["severity"] for f in report["findings"] if f["status"] not in ("note", "rejected"))
    lines = ["## Cassandra findings", "",
             ", ".join(f"{severity.capitalize()} {findings[severity]}" for severity in ("high", "medium", "low")),
             "", "## What was not checked", ""]
    if report["error"]:
        lines.append("The audit did not complete. Coverage may be incomplete.")
        lines.append("")
    unchecked = [c for c in report["coverage"] if not c["checked"]]
    for item in unchecked:
        text = item["surface"]
        if item["reason"]:
            text += f": {item['reason']}"
        if item["functions"]:
            text += f" ({', '.join(item['functions'])})"
        lines.append(f"- {markdown(text, key)}")
    if not unchecked and not report["error"]:
        lines.append("No unchecked areas were reported.")
    return "\n".join(lines) + "\n", findings["high"]


def append(file: str, text: str) -> None:
    with Path(os.environ[file]).open("a", encoding="utf-8") as stream:
        stream.write(text)


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # A Windows console cannot print every character.
    workspace = Path(os.environ["GITHUB_WORKSPACE"]).resolve()
    key = os.environ["CASSANDRA_API_KEY"]
    fail_on = os.environ["CASSANDRA_FAIL_ON"]
    if fail_on not in ("none", "high"):
        print("fail-on must be none or high.")
        return 1
    if not all(os.environ[name].strip() for name in ("CASSANDRA_API_URL", "CASSANDRA_API_KEY", "CASSANDRA_MODEL")):
        print("api-url, api-key, and model are required.")
        return 1
    try:
        path = contract_path(workspace, os.environ["CASSANDRA_CONTRACT"])
    except (OSError, RuntimeError, ValueError):
        print("contract must resolve to a .sol file inside GITHUB_WORKSPACE and cannot start with '-'.")
        return 1

    # Keep the raw report in temporary storage until it is ready to publish.
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        sarif = Path(tmp) / "audit.sarif"
        exe = Path(sysconfig.get_path("scripts")) / ("cassandra.exe" if os.name == "nt" else "cassandra")
        result = subprocess.run([str(exe), "audit", str(path), "--json", "--sarif", str(sarif)],
                                cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, encoding="utf-8", errors="replace")
        # The bar keeps GitHub from running a "::command" that a contract or a server put into the text.
        for line in result.stderr.replace(key, "[redacted]").splitlines()[-40:]:
            print("|", line, flush=True)
        try:
            report = json.loads(result.stdout)
            data = json.loads(sarif.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            append("GITHUB_STEP_SUMMARY", "## What was not checked\n\nThe audit produced no usable report.\n")
            print("The audit did not produce a usable report.")
            return 1

    summary, high = summarize(report, key)
    append("GITHUB_STEP_SUMMARY", summary)
    # The CLI writes paths relative to its working directory. GitHub needs the caller's paths.
    uri = quote(path.relative_to(workspace).as_posix())
    for run in data["runs"]:
        for finding in run["results"]:
            for location in finding["locations"]:
                location["physicalLocation"]["artifactLocation"]["uri"] = uri
    content = json.dumps(data, indent=2, ensure_ascii=False)
    if json.dumps(key, ensure_ascii=False)[1:-1] in content:
        print("The SARIF report contained the API key and was discarded.")
        return 1
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.environ["RUNNER_TEMP"],
                                     prefix="cassandra-", suffix=".sarif", delete=False) as stream:
        stream.write(content)
    append("GITHUB_OUTPUT", f"sarif={stream.name}\n")
    if result.returncode or report["error"]:
        print("The audit did not complete. See the SARIF report for details.")
        return 1
    if fail_on == "high" and high:
        print("The audit reported a high-severity finding.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
