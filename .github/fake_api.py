import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
seen = []
def fill(n, defs):
    if "$ref" in n: return fill(defs[n["$ref"].split("/")[-1]], defs)
    if "enum" in n: return n["enum"][0]
    if "const" in n: return n["const"]
    if "anyOf" in n: return fill(n["anyOf"][0], defs)
    t = n.get("type")
    if t == "object": return {k: fill(v, defs) for k, v in n.get("properties", {}).items()}
    if t == "array": return [fill(n["items"], defs)] if n.get("minItems") else []
    return {"string": "x", "integer": 1, "number": 0.5, "boolean": True}[t]
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s = b["response_format"]["json_schema"]["schema"]
        seen.append((self.headers["Authorization"], b["model"]))
        code = 429 if len(seen) == 2 else 200
        r = {"error": "rate limit"} if code == 429 else {"choices": [{"message": {"content": json.dumps(fill(s, s.get("$defs", {})))}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
        d = json.dumps(r).encode(); self.send_response(code); self.send_header("Content-Length", str(len(d))); self.send_header("Retry-After", "1"); self.end_headers(); self.wfile.write(d)
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", 8901), H).serve_forever()
