"""Run the audit from the action checkout and report back to GitHub Actions."""

import json
import os
import re
import string
import subprocess
import sys
import sysconfig
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from cassandra_audit.project import audit_files
from cassandra_audit.sarif import to_sarif
from cassandra_audit.schema import Report


def contract_path(workspace: Path, value: str) -> Path:
    if not value or value.startswith("-"):
        raise ValueError("contract must be a path and cannot start with '-'.")
    candidate = workspace / value
    if not Path(os.path.abspath(candidate)).is_relative_to(workspace):
        raise ValueError("contract must stay inside GITHUB_WORKSPACE.")
    path = candidate.resolve()
    if path.parts[:len(workspace.parts)] != workspace.parts or not (
        path.is_dir() or path.suffix == ".sol" and path.is_file()
    ):
        raise ValueError("contract must resolve to a .sol file or folder inside GITHUB_WORKSPACE.")
    return path


def markdown(text: str, key: str) -> str:
    text = " ".join((text.replace(key, "[redacted]") if key else text).split())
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


def changed_paths(workspace: Path) -> set[bytes]:
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        base = event["pull_request"]["base"]["sha"]
        if not isinstance(base, str) or not re.fullmatch(r"[0-9a-fA-F]{40,64}", base):
            raise ValueError
    except (KeyError, OSError, RecursionError, TypeError, ValueError):
        raise ValueError("The pull request event must contain a valid base SHA.") from None

    env = dict(os.environ, GIT_NO_LAZY_FETCH="1")
    try:
        tip = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"],
                             cwd=workspace, env=env, capture_output=True)
        if tip.returncode:
            raise ValueError("The pull request base commit is missing. Set fetch-depth: 0 on actions/checkout.")
        diff = subprocess.run(["git", "diff", "--name-only", "-z", "--diff-filter=ACMR", f"{base}...HEAD", "--"],
                              cwd=workspace, env=env, capture_output=True)
    except OSError:
        raise ValueError("Could not run Git in GITHUB_WORKSPACE.") from None
    if diff.returncode:
        raise ValueError("Could not diff the pull request. Set fetch-depth: 0 on actions/checkout.")
    return set(diff.stdout.split(b"\0"))


def run_audit(path: Path, key: str, files: tuple[Path, ...] = ()) -> subprocess.CompletedProcess:
    exe = Path(sysconfig.get_path("scripts")) / ("cassandra.exe" if os.name == "nt" else "cassandra")
    command = [str(exe), "audit", str(path), "--json"]
    if files:
        command = [sys.executable, "-I", "-X", "utf8", "-c",
                   "import sys; from pathlib import Path; from cassandra_audit.agents.cross import review; "
                   "print(review(list(map(Path, sys.argv[2:])), Path(sys.argv[1])).model_dump_json())",
                   str(path), *map(str, files)]
    result = subprocess.run(command,
                            cwd=Path(__file__).resolve().parents[1],
                            capture_output=True, encoding="utf-8", errors="replace")
    # The bar keeps GitHub from running a "::command" that a contract or a server put into the text.
    stderr = result.stderr.replace(key, "[redacted]") if key else result.stderr
    for line in stderr.splitlines()[-40:]:
        print("|", line, flush=True)
    return result


def audit_contracts(workspace: Path, target: Path, key: str, fail_on: str) -> int:
    single = target.is_file()
    if single:
        files = [target]
    else:
        try:
            maximum = int(os.getenv("CASSANDRA_MAX_FILES", "5"))
            if maximum < 0:
                raise ValueError
        except ValueError:
            print("max-files must be a non-negative integer.")
            return 1
        changed_only = os.getenv("CASSANDRA_CHANGED_ONLY", "true")
        if changed_only not in ("true", "false"):
            print("changed-only must be true or false.")
            return 1
        pull_request = changed_only == "true" and os.getenv("GITHUB_EVENT_NAME") == "pull_request"
        try:
            changed = changed_paths(workspace) if pull_request else None
            files, skipped = audit_files(target)
        except ValueError as error:
            print(str(error).replace(key, "[redacted]") if key else str(error))
            return 1
        except OSError:
            print("Could not list contracts in the requested folder.")
            return 1
        if changed is not None:
            selected = [path for path in files if os.fsencode(path.relative_to(workspace).as_posix()) in changed]
            skipped["unchanged contract files"] += len(files) - len(selected)
            files = selected
        if len(files) > maximum:
            print(f"{len(files)} contract files to audit. Raise max-files or name a smaller folder.")
            return 1
        if not files:
            message = "No contract files changed in the pull request." if pull_request else "No auditable contract files found."
            append("GITHUB_STEP_SUMMARY", f"{message}\n")
        for reason, count in sorted(skipped.items()):
            if count:
                append("GITHUB_STEP_SUMMARY", f"- Left out: {count} {reason}\n")
        if not files and not pull_request:
            print(message)
            return 1

    reports, high = [], 0
    audited = []
    escaped_key = json.dumps(key, ensure_ascii=False)[1:-1]
    for path in files + ([target] if not single and len(files) >= 2 else []):
        cross = not single and path == target
        if cross and len(audited) < 2:
            break
        uri = path.relative_to(workspace).as_posix()
        try:
            encoded_uri = quote(uri)
        except UnicodeError:
            name = uri.encode("utf-8", "backslashreplace").decode("utf-8")
            append("GITHUB_STEP_SUMMARY", f"\n# {markdown(name, key)}\n\nThe file path is not valid UTF-8.\n")
            reports.append((Report(target="", error="A contract file path is not valid UTF-8."), ""))
            continue
        try:
            path = contract_path(workspace, str(path))
            if cross:
                result = run_audit(path, key, tuple(audited))
            else:
                audited.append(path)
                result = run_audit(path, key)
            report = Report.model_validate_json(result.stdout)
            if result.returncode and not report.error:
                report.error = "The audit exited unsuccessfully."
        except (OSError, RuntimeError, ValueError):
            report = Report(target=uri, error="The audit produced no usable report.")
        summary, count = summarize(report.model_dump(), key)
        heading = "Contracts together" if cross else markdown(uri, key)
        append("GITHUB_STEP_SUMMARY", summary if single else f"\n# {heading}\n\n{summary}")
        high += count
        redaction = ""
        if key and (key in uri or key in encoded_uri):
            redaction = "The file path contained the API key and was discarded."
        elif key and escaped_key in report.model_dump_json():
            redaction = "The report contained the API key and was discarded."
        if redaction:
            if single:
                print(redaction)
                return 1
            report, uri = Report(target="", error=redaction), ""
        if cross:
            for item, file_uri in reports:
                if file_uri:
                    name = Path(file_uri).relative_to(target.relative_to(workspace)).as_posix()
                    item.findings.extend(f for f in report.findings if f.contract == name)
            report.findings.clear()
        reports.append((report, uri))
    return publish(to_sarif(reports), key, any(report.error for report, _ in reports), fail_on, high)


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
    # Ollama ignores this public placeholder on the loopback endpoint.
    if key == "local" and os.environ["CASSANDRA_API_URL"] == "http://127.0.0.1:11434/v1":
        key = ""
    try:
        path = contract_path(workspace, os.environ["CASSANDRA_CONTRACT"])
    except (OSError, RuntimeError, ValueError):
        print("contract must resolve to a .sol file or folder inside GITHUB_WORKSPACE and cannot start with '-'.")
        return 1
    return audit_contracts(workspace, path, key, fail_on)


def publish(data: dict, key: str, failed: bool, fail_on: str, high: int) -> int:
    content = json.dumps(data, indent=2, ensure_ascii=False)
    if key and json.dumps(key, ensure_ascii=False)[1:-1] in content:
        print("The SARIF report contained the API key and was discarded.")
        return 1
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.environ["RUNNER_TEMP"],
                                     prefix="cassandra-", suffix=".sarif", delete=False) as stream:
        stream.write(content)
    append("GITHUB_OUTPUT", f"sarif={stream.name}\n")
    if failed:
        print("The audit did not complete. See the SARIF report for details.")
        return 1
    if fail_on == "high" and high:
        print("The audit reported a high-severity finding.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
