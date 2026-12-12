"""Build the cached transcript JSON per video: original Hindi lines + English per line.

English comes from YouTube's auto-translation when YouTube serves it, otherwise from
Groq in batches (cached). If neither is available yet, `en` stays null and the
`translate` CLI command can fill it in later without refetching anything.
"""
from __future__ import annotations

import json
import os
import re

from . import config, youtube
from .romanize import romanize
from .groq_client import GroqUnavailable, chat

TRANSLATE_MODEL = os.getenv("TRANSLATE_MODEL", "llama-3.1-8b-instant")
BATCH = 40


def path_for(video_id: str):
    return config.TRANSCRIPTS / f"{video_id}.json"


def load(video_id: str) -> dict:
    t = json.loads(path_for(video_id).read_text(encoding="utf-8"))
    if t["lines"] and "roman" not in t["lines"][0]:  # backfill older cache files
        for l in t["lines"]:
            l["roman"] = romanize(l["text"])
        save(t)
    return t


def save(t: dict) -> None:
    path_for(t["video_id"]).write_text(json.dumps(t, ensure_ascii=False, indent=0), encoding="utf-8")


def build(video: dict, try_youtube_en: bool = True) -> dict:
    vid = video["video_id"]
    if path_for(vid).exists():
        return load(vid)
    src = youtube.fetch_captions(vid, "hi")
    if src is None:
        raise RuntimeError(f"{vid}: no Hindi captions (Whisper fallback needed)")
    lines = youtube.parse_json3(src)
    for l in lines:
        l["roman"] = romanize(l["text"])
        l["en"] = None
    en_source = None
    if try_youtube_en:
        en_path = youtube.fetch_captions(vid, "en")
        if en_path is not None:
            _align_english(lines, youtube.parse_json3(en_path))
            en_source = "youtube-auto-translate"
    t = {"video_id": vid, "title": video["title"], "source_lang": "hi",
         "en_source": en_source, "lines": lines}
    save(t)
    return t


def _align_english(lines: list[dict], en_lines: list[dict]) -> None:
    """YouTube's translated track reuses the original timing; match by start time."""
    j = 0
    for l in lines:
        while j + 1 < len(en_lines) and abs(en_lines[j + 1]["start"] - l["start"]) <= abs(en_lines[j]["start"] - l["start"]):
            j += 1
        if en_lines and abs(en_lines[j]["start"] - l["start"]) < 1.0:
            l["en"] = en_lines[j]["text"]


SYSTEM = (
    "You translate Hindi lecture captions (auto-generated, Devanagari; English tech terms are "
    "written phonetically, e.g. वेक्टर स्टोर = vector store, लैंग चेन = LangChain, रैग = RAG) into "
    "natural English. Keep technical terms in their normal English spelling. Captions are fragments "
    "of running speech: translate each line on its own, do not merge or drop lines. Return JSON "
    '{"lines": {"<id>": "<english>", ...}} with exactly the ids given.'
)


def translate_missing(video_id: str, model: str = TRANSLATE_MODEL, limit_batches: int | None = None) -> int:
    """Fill null `en` fields with Groq, BATCH lines per request. Returns lines translated."""
    t = load(video_id)
    todo = [i for i, l in enumerate(t["lines"]) if not l.get("en")]
    done = 0
    for b, k in enumerate(range(0, len(todo), BATCH)):
        if limit_batches is not None and b >= limit_batches:
            break
        ids = todo[k:k + BATCH]
        payload = {str(i): t["lines"][i]["text"] for i in ids}
        try:
            out = chat(
                [{"role": "system", "content": SYSTEM},
                 {"role": "user", "content": json.dumps({"lines": payload}, ensure_ascii=False)}],
                model=model, json_mode=True, max_tokens=4000,
            )
        except GroqUnavailable:
            raise
        got = json.loads(out).get("lines", {})
        for i in ids:
            en = got.get(str(i))
            if isinstance(en, str) and en.strip():
                t["lines"][i]["en"] = re.sub(r"\s+", " ", en).strip()
                done += 1
        t["en_source"] = t.get("en_source") or f"groq:{model}"
        save(t)  # save after every batch so an interrupted run resumes
    return done
