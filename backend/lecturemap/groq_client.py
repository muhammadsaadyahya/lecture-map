"""Tiny Groq chat client (OpenAI-compatible REST) with on-disk cache and polite retries.

Free-tier limits are small, so every call is cached by a hash of (model, messages, params)
and 429s are retried after the server's retry-after hint.
"""
from __future__ import annotations

import hashlib
import json
import time

import requests

from . import config

API = "https://api.groq.com/openai/v1/chat/completions"
CACHE = config.DATA / "cache" / "groq"
CACHE.mkdir(parents=True, exist_ok=True)

_last_call = 0.0
MIN_INTERVAL_S = 2.5  # stays under ~30 requests/minute


class GroqUnavailable(RuntimeError):
    pass


def chat(messages: list[dict], model: str, temperature: float = 0.0,
         max_tokens: int = 1024, json_mode: bool = False, use_cache: bool = True) -> str:
    if not config.GROQ_API_KEY:
        raise GroqUnavailable("GROQ_API_KEY is not set in .env")
    body = {"model": model, "messages": messages, "temperature": temperature,
            "max_tokens": max_tokens}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    key = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cached = CACHE / f"{key}.json"
    if use_cache and cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))["content"]

    global _last_call
    for attempt in range(6):
        wait = MIN_INTERVAL_S - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.time()
        r = requests.post(API, json=body, timeout=120,
                          headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"})
        if r.status_code == 429 or r.status_code >= 500:
            retry = float(r.headers.get("retry-after", 0) or 0)
            time.sleep(max(retry, 5 * (attempt + 1)))
            continue
        if r.status_code != 200:
            raise RuntimeError(f"Groq HTTP {r.status_code}: {r.text[:300]}")
        content = r.json()["choices"][0]["message"]["content"]
        cached.write_text(json.dumps({"model": model, "content": content}, ensure_ascii=False),
                          encoding="utf-8")
        return content
    raise RuntimeError("Groq: still rate-limited after retries")
