import json
import os
import re
import subprocess
import sys
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from cassandra_audit.mcp_server.tools import _compiler
from cassandra_audit.project import directives


def test_audit_cli(tmp_path):
    root = Path(__file__).resolve().parents[1]
    contract = Path("examples/Treasury.sol")
    source = (root / contract).read_text(encoding="utf-8")
    pragmas = [value for kind, value in directives(source) if kind == "pragma"]
    if _compiler(pragmas, tmp_path) is None:
        pytest.skip(f"No installed solc for {', '.join(pragmas)}")

    checks = [
        {"function": "Treasury.deposit", "line": number, "quote": line, "why": "Records the deposit."}
        for number, line in enumerate(source.splitlines(), 1)
        if line.strip().startswith(("require(msg.value > 0", "balances[msg.sender] += msg.value"))
    ]
    calls = []
    workers = []

    class Chat(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/v1/chat/completions" or self.headers.get("Authorization") != "Bearer local-test-key":
                self.send_error(400)
                return
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            schema = request["response_format"]["json_schema"]["schema"]["title"]
            prompt = request["messages"][0]["content"]
            calls.append(schema)
            if schema == "Plan":
                answer = {"assignments": []}
            elif schema == "WorkerResult":
                workers.append(prompt.splitlines()[0])
                answer = {"findings": [], "checks": checks}
            elif schema == "QuoteChecks":
                answer = {"checks": []}
            elif schema == "Judgement":
                # Reject the fixture's findings so citations have nothing to look up.
                answer = {"verdicts": [
                    {"index": int(index), "ruling": "wrong", "duplicate_of": None, "reason": "Fixture verdict."}
                    for index in re.findall(r"^\[(\d+)\] \{", prompt, re.M)
                ]}
            else:
                self.send_error(400)
                return
            body = json.dumps({"choices": [{"message": {"content": json.dumps(answer)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Chat) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            result = subprocess.run(
                [sys.executable, "-c", "from cassandra_audit.cli import main; raise SystemExit(main())",
                 "audit", contract.as_posix(), "--json"],
                cwd=root, capture_output=True, encoding="utf-8", errors="replace", timeout=180,
                env=dict(os.environ, CASSANDRA_API_URL=f"http://127.0.0.1:{server.server_port}/v1",
                         CASSANDRA_API_KEY="local-test-key", CASSANDRA_MODEL="local-test-model",
                         CASSANDRA_TIMEOUT="20", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                         TMP=str(tmp_path), TEMP=str(tmp_path), TMPDIR=str(tmp_path)),
            )
        finally:
            server.shutdown()
            thread.join()

    assert result.returncode == 0, (result.stdout, result.stderr)
    report = json.loads(result.stdout)
    assert not [gap for gap in report["coverage"] if not gap["checked"] and gap["surface"] in ("slither", "judge")]
    assert report["findings"]
    assert all(finding["source"] == "slither" and finding["status"] == "rejected" for finding in report["findings"])
    assert Counter(calls) == {"Plan": 1, "WorkerResult": 6, "QuoteChecks": 6, "Judgement": 1}
    assert len(set(workers)) == 6
    assert any(item["checked"] and "Treasury.deposit" in item["functions"] for item in report["coverage"])
