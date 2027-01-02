"""Standard library worker for an OpenAI-compatible chat completions endpoint."""

import json
import os
import random
import re
import sys
import time
import unicodedata
from datetime import UTC
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


EXHAUSTED = re.compile(r"\binsufficient[_ -]quota\b|\bexceeded your (?:current )?quota\b"
                       r"|\bbilling[ _](?:(?:hard[ _])?limit(?:_reached)?|not[ _]active)\b"
                       r"|\b(?:credits?|credit balance|quota).{0,30}\b(?:exhausted|depleted|used up|exceeded)\b"
                       r"|\b(?:out of|insufficient) credits?\b", re.I)
SPENT = re.compile(EXHAUSTED.pattern + r"|RESOURCE_EXHAUSTED|\b429\b|\blimit reached\b|\bquota reached\b"
                   r"|\b(usage|session|weekly|hour|rate|your) limit\b", re.I)
ANSWER_LIMIT = 10 * 1024 * 1024


class QuotaReached(RuntimeError):
    pass


def api_base() -> str:
    return os.getenv("CASSANDRA_API_URL", "").strip()


def api_host(base: str) -> str:
    if "?" in base or "#" in base:
        raise ValueError("CASSANDRA_API_URL cannot contain a query or fragment.")
    if any(c.isspace() or ord(c) < 32 or c in "\\\x7f" for c in base):
        raise ValueError("CASSANDRA_API_URL must be a valid URL.")
    try:
        url = urlsplit(base)
        port = url.port
    except ValueError:
        raise ValueError("CASSANDRA_API_URL must be a valid URL.") from None
    if "@" in url.netloc:
        raise ValueError("CASSANDRA_API_URL cannot contain user info.")
    if not url.hostname or not re.fullmatch(r"(?:\[[0-9a-fA-F:.]+\]|[A-Za-z0-9._-]+)(?::[0-9]+)?", url.netloc) or port == 0:
        raise ValueError("CASSANDRA_API_URL must have a valid host and port.")
    if url.scheme not in ("http", "https"):
        raise ValueError("CASSANDRA_API_URL must use HTTPS or local HTTP.")
    if url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("CASSANDRA_API_URL can use HTTP only for localhost, 127.0.0.1 or ::1.")
    return url.hostname


class NoRedirect(HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        fp.close()
        raise RuntimeError("The chat API redirect was refused.")

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _quota(text: str, key: str) -> bool:
    return bool(SPENT.search(text.replace(key, "") if key else text))


def _error_text(text: str, key: str) -> str:
    try:
        result = json.loads(text)
    except (ValueError, RecursionError):
        result = None
    error = result.get("error") if isinstance(result, dict) else None
    if isinstance(error, dict) and isinstance(message := error.get("message"), str) and message.strip():
        text = message
    if key:
        for spelling in (json.dumps(key)[1:-1], json.dumps(key, ensure_ascii=False)[1:-1], key):
            text = text.replace(spelling, "")
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Zl", "Zp"))
    return (text.replace(key, "") if key else text).strip()[:800]


def _retry_delay(value: str, attempt: int) -> float:
    try:
        value = value.strip()
        if value.isascii() and value.isdigit():
            digits = value.lstrip("0")
            return 60 if len(digits) > 2 else min(60, int(digits or "0"))
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return min(60, max(0, date.timestamp() - time.time()))
    except (ValueError, OverflowError, OSError):
        return 2 ** (attempt + 1) + random.uniform(0, 0.5)


def _request(body: bytes, timeout: float = 240) -> dict:
    # The caller stops this process at `timeout`, so leave some of it for an answer.
    last_wait = time.monotonic() + timeout * 0.9
    base = api_base()
    try:
        api_host(base)
    except ValueError as e:
        raise RuntimeError(str(e)) from None
    key = os.getenv("CASSANDRA_API_KEY", "")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    url = base.rstrip("/") + "/chat/completions"
    proxy = ProxyHandler() if urlsplit(base).scheme == "https" else ProxyHandler({})
    opener = build_opener(proxy, NoRedirect())
    for attempt in range(5):
        # The opener may change a request in place while preparing a proxy tunnel.
        request = Request(url, body, headers, method="POST")
        try:
            with opener.open(request) as response:
                raw = response.read(ANSWER_LIMIT + 1)
            break
        except HTTPError as e:
            with e:
                if 300 <= e.code < 400:
                    raise RuntimeError("The chat API redirect was refused.") from None
                if e.code in (401, 403):
                    raise RuntimeError("The chat API did not accept the key.") from None
                error = e.read(ANSWER_LIMIT).decode("utf-8", errors="replace")
            exhausted = EXHAUSTED.search(error.replace(key, "") if key else error)
            if e.code in (429, 503):
                delay = _retry_delay(e.headers.get("Retry-After", ""), attempt)
                if exhausted or attempt == 4 or time.monotonic() + delay > last_wait:
                    # A server that stays busy also hands the prompt to the next model.
                    raise QuotaReached("The chat API stayed unavailable (HTTP 503)." if e.code == 503 and not exhausted
                                       else "The chat API quota was reached.") from None
                time.sleep(delay)
            else:
                detail = _error_text(error, key)
                status = f"The chat API returned HTTP {e.code}."
                if exhausted:
                    raise QuotaReached(f"The chat API quota was reached. {status} {detail}".rstrip()) from None
                raise RuntimeError(f"{status} {detail}".rstrip()) from None
        except URLError as e:
            raise RuntimeError(f"The chat API could not be reached: {e.reason}") from None
    if len(raw) > ANSWER_LIMIT:
        raise RuntimeError("The chat API answer exceeded 10 MB.")
    try:
        result = json.loads(raw)
    except ValueError:
        raise RuntimeError("The chat API response is not JSON.") from None
    if not isinstance(result, dict):
        raise RuntimeError("The chat API response has no choices.")
    if result.get("error") and _quota(str(result["error"]), key):
        raise QuotaReached("The chat API quota was reached.")
    choices = result.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choice := choices[0], dict):
        raise RuntimeError("The chat API response has no choices.")
    if choice.get("finish_reason") == "length":
        raise RuntimeError("The chat API answer was cut short.")
    if choice.get("finish_reason") == "content_filter":
        raise RuntimeError("The chat API answer was blocked by a content filter.")
    message = choice.get("message")
    if not isinstance(message, dict):
        raise RuntimeError("The chat API response has no message.")
    if message.get("refusal"):
        raise RuntimeError("The chat API model refused the request.")
    content = message.get("content")
    try:
        json.loads(content)
    except (TypeError, ValueError):
        raise RuntimeError("The chat API answer is not JSON.") from None
    usage = result.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    tokens = {}
    for field in ("prompt_tokens", "completion_tokens"):
        count = usage.get(field)
        tokens[field] = count if type(count) is int and count >= 0 else 0
    return {"answer": content, **tokens}


if __name__ == "__main__":
    try:
        result = _request(sys.stdin.buffer.read(), float(sys.argv[1]))
    except RuntimeError as error:
        result = {"error": str(error), "quota": isinstance(error, QuotaReached)}
    except Exception:
        result = {"error": "The chat API request failed."}
    print(json.dumps(result))
