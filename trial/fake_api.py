"""Stand-in for the structured chat completions calls used by the trial."""

import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


TITLE = "Treasury withdrawal reentrancy"


def answer(case, prompt, fields):
    if "assignments" in fields:
        return {"assignments": []}
    if "verdicts" in fields:
        listing = re.search(r"<findings-[^>]+>\n(.*?)\n</findings-", prompt, re.S)[1]
        verdicts = []
        for index, item in re.findall(r"^\[(\d+)\] (.+)$", listing, re.M):
            title = json.loads(item)["title"]
            reason = {
                TITLE: "Line 26 makes the external call before line 28 clears the balance.",
                "Slither: tx-origin": "The require in checkOrigin uses tx.origin.",
            }.get(title)
            verdicts.append(dict(index=int(index), duplicate_of=None,
                                 ruling="bug" if reason else "wrong",
                                 reason=reason or "Outside this trial's findings."))
        return {"verdicts": verdicts}
    if {"findings", "checks"} <= fields.keys():
        if case == "treasury" and prompt.startswith(
            "You are a smart contract auditor who only looks for: reentrancy."
        ):
            quote = '        (bool ok,) = msg.sender.call{value: amount}("");'
            return {
                "findings": [dict(function="Treasury.withdraw", lines=[26, 27, 28],
                                  bug_class="reentrancy", severity="high", title=TITLE,
                                  explanation=f"{quote.strip()} precedes balances[msg.sender] = 0.",
                                  confidence=1)],
                "checks": [dict(function="Treasury.withdraw", line=26, quote=quote,
                                why="The external call precedes the balance reset.")],
            }
        return {"findings": [], "checks": []}
    raise ValueError("Unexpected response schema")


def main(case, requests):
    stats = dict(count=0, invalid=0, rate_limited=0, retried=False)
    limited_body = None

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            nonlocal limited_body
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            body = json.loads(raw)
            stats["count"] += 1
            status = 200
            if (self.path != "/v1/chat/completions"
                    or self.headers.get_all("Authorization") != [f"Bearer {os.environ['TRIAL_KEY']}"]
                    or body["model"] != os.environ["TRIAL_MODEL"]):
                stats["invalid"] += 1
                status, response = 400, {"error": "Unexpected endpoint, authorization or model"}
            elif case == "treasury" and stats["count"] == 2:
                limited_body = raw
                stats["rate_limited"] += 1
                status, response = 429, {"error": "rate limit"}
            else:
                stats["retried"] |= raw == limited_body
                fields = body["response_format"]["json_schema"]["schema"]["properties"]
                content = json.dumps(answer(case, body["messages"][0]["content"], fields))
                response = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}
            requests.write_text(json.dumps(stats), encoding="utf-8")
            data = json.dumps(response).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            if status == 429:
                self.send_header("Retry-After", "1")
            self.end_headers()
            self.wfile.write(data)

    with HTTPServer(("127.0.0.1", 8901), Handler) as server:
        requests.write_text(json.dumps(stats), encoding="utf-8")
        server.serve_forever()


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
