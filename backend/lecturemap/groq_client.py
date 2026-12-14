"""Tiny Groq chat client (OpenAI-compatible REST) with on-disk cache and polite retries.

Free-tier limits are small, so every call is cached by a hash of (model, messages, params)
and 429s are retried after the server's retry-after hint.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time

import requests

from . import config

API = "https://api.groq.com/openai/v1/chat/completions"
CACHE = config.DATA / "cache" / "groq"
CACHE.mkdir(parents=True, exist_ok=True)

_last_call = 0.0
_lock = threading.Lock()  # FastAPI runs sync endpoints in threads; keep calls spaced
USAGE_LOG = config.DATA / "cache" / "groq_usage.jsonl"
MIN_INTERVAL_S = 2.5  # stays under ~30 requests/minute


class GroqUnavailable(RuntimeError):
    pass


def chat(messages: list[dict], model: str, temperature: float = 0.0,
         max_tokens: int = 1024, json_mode: bool = False, use_cache: bool = True,
         reasoning_effort: str | None = None, purpose: str = "") -> str:
    """One chat completion. max_tokens covers reasoning + answer for reasoning models."""
    if not config.GROQ_API_KEY:
        raise GroqUnavailable("GROQ_API_KEY is not set in .env")
    body = {"model": model, "messages": messages, "temperature": temperature,
            "max_completion_tokens": max_tokens}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    key = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cached = CACHE / f"{key}.json"
    if use_cache and cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))["content"]

    global _last_call
    for attempt in range(6):
        with _lock:
            wait = MIN_INTERVAL_S - (time.time() - _last_call)
            if wait > 0:
                time.sleep(wait)
            _last_call = time.time()
        try:
            r = requests.post(API, json=body, timeout=120,
                              headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"})
        except (requests.ConnectionError, requests.Timeout):  # DNS blips / dropped connections
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code == 429 and "per day" in r.text:  # daily quota: waiting minutes won't help
            m = re.search(r"try again in ([\w.]+)", r.text)
            raise GroqUnavailable(f"daily limit reached for {model}" + (f"; try again in {m.group(1)}" if m else ""))
        if r.status_code == 429 or r.status_code >= 500:
            retry = float(r.headers.get("retry-after", 0) or 0)
            time.sleep(max(retry, 5 * (attempt + 1)))
            continue
        if r.status_code != 200:
            raise RuntimeError(f"Groq HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        content = data["choices"][0]["message"].get("content") or ""
        u = data.get("usage", {})
        with USAGE_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "model": model, "purpose": purpose,
                                "in": u.get("prompt_tokens"), "out": u.get("completion_tokens")}) + "\n")
        cached.write_text(json.dumps({"model": model, "content": content}, ensure_ascii=False),
                          encoding="utf-8")
        return content
    raise RuntimeError("Groq: still rate-limited or unreachable after retries")
