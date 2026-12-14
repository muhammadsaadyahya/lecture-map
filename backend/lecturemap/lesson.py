"""Build me a lesson: 4-6 clips on a topic, ordered basics -> advanced, played back to back.

1. Candidates come from the topic map: every 'main explanation' span, then the strongest 'quick mentions',
   up to MAX_CANDIDATES. Each gets a short English excerpt from its strongest chunk.
2. One Groq call picks 4-6 candidates, orders them from basics to advanced, may trim each to a sub-range,
   and writes a title card + one line per clip.
3. Code verifies every clip: its candidate exists, its times lie inside the candidate's span (+-3 s), and it
   lasts MIN_CLIP_S..MAX_CLIP_S. A clip that fails is replaced by a safe window around the span's peak.
   Without Groq (or if the call fails) the lesson is the strongest main spans in course order.
"""
from __future__ import annotations

import json
from functools import lru_cache

from . import config
from .answer import ANSWER_MODEL, LANG_RULE, clock, label, parse_clock
from .glossary import fix_terms
from .lang import question_language
from .topic_map import topic_map

MAX_CANDIDATES = 10
MIN_CLIPS, MAX_CLIPS = 4, 6
MIN_CLIP_S, MAX_CLIP_S = 40, 480
LONG_SPAN_WINDOW_S = 360   # a long span is cut to this window, starting just before its strongest part
EXCERPT_WORDS = 70
TOLERANCE_S = 3

SYSTEM = """You build a short video lesson from clips of a lecture course (CampusX, "Generative AI using LangChain", taught in Hindi/Urdu; excerpts are English translations).

Pick {lo}-{hi} CANDIDATES that together teach the TOPIC, and order them from basics to advanced: what it is and why first, then how it works and code, then variations or advanced use. Prefer "main" candidates; use a "mention" only if it adds something the others don't. Don't pick two clips that cover the same thing.
You may trim a clip to a sub-range inside its candidate's range (at least 40 seconds, at most 8 minutes); if unsure, keep the full range.
Card titles and lines must only use what the excerpts say. {lang_rule}

Return JSON only:
{{"title": "lesson title, max 8 words", "clips": [{{"id": "c1", "start": "m:ss", "end": "m:ss", "card": "clip title, max 6 words", "why": "one sentence: what this clip teaches"}}]}}"""

# added only when search already flagged the topic as a weak match, so a covered topic is never refused
WEAK_RULE = """

These candidates are weak matches. If none of them actually teaches the TOPIC (they only share words with it, or are about something else), return exactly {"not_covered": true, "clips": []}."""

NOT_COVERED_LESSON = "The course doesn't teach this, so there's no lesson for it."


@lru_cache(maxsize=32)
def _chunk_texts(video_id: str) -> tuple:
    return tuple(json.loads((config.CHUNKS / f"{video_id}.json").read_text(encoding="utf-8")))


def _excerpt(video_id: str, t: float) -> str:
    """English text of the chunk that starts at (or contains) t, cut to EXCERPT_WORDS. Short by design."""
    chunks = _chunk_texts(video_id)
    c = min(chunks, key=lambda c: abs(c["start"] - t))
    words = (c.get("text_en") or "").split()
    return fix_terms(" ".join(words[:EXCERPT_WORDS]) + (" …" if len(words) > EXCERPT_WORDS else ""))


def candidates(topic: str) -> tuple[list[dict], dict]:
    m = topic_map(topic)
    spans = [{**sp, "video": v} for v in m["videos"] for sp in v["spans"]]
    main = sorted((s for s in spans if s["kind"] == "main"), key=lambda s: -s["peak"])
    mention = sorted((s for s in spans if s["kind"] == "mention"), key=lambda s: -s["peak"])
    picked = (main + mention)[:MAX_CANDIDATES]
    picked.sort(key=lambda s: (s["video"]["video_no"], s["start"]))
    out = []
    for i, s in enumerate(picked, 1):
        v = s["video"]
        out.append({
            "id": f"c{i}", "video_id": v["video_id"], "video_no": v["video_no"], "title": v["title"],
            "duration": v["duration"], "embeddable": v["embeddable"], "label": label(v["video_no"]),
            "chapter": s["chapter"], "kind": s["kind"], "peak": s["peak"], "peak_start": s["peak_start"],
            "start": s["start"], "end": s["end"], "excerpt": _excerpt(v["video_id"], s["peak_start"]),
        })
    return out, m


def safe_window(c: dict) -> tuple[float, float]:
    """The whole span if it is short enough, else a window starting just before its strongest chunk."""
    if c["end"] - c["start"] <= MAX_CLIP_S:
        start, end = c["start"], c["end"]
    else:
        start = max(c["start"], c["peak_start"] - 20)
        end = min(c["end"], start + LONG_SPAN_WINDOW_S)
        start = max(c["start"], min(start, end - LONG_SPAN_WINDOW_S))
    if end - start < MIN_CLIP_S:  # a lone 60 s chunk is fine; pad anything shorter inside the video
        end = min(c["duration"], start + MIN_CLIP_S)
    return start, end


def verify_clip(clip: dict, cands: dict[str, dict]) -> tuple[dict | None, str]:
    """Returns (verified clip, note). note is 'ok', 'trimmed-fallback' or why it was dropped."""
    c = cands.get(str(clip.get("id", "")))
    if not c:
        return None, "unknown candidate id"
    try:
        start, end = parse_clock(str(clip["start"])), parse_clock(str(clip["end"]))
        inside = c["start"] - TOLERANCE_S <= start < end <= c["end"] + TOLERANCE_S
        ok = inside and MIN_CLIP_S <= end - start <= MAX_CLIP_S
    except (KeyError, ValueError):
        ok = False
    note = "ok"
    if not ok:
        start, end = safe_window(c)
        note = "times outside the span or wrong length: replaced by a safe window"
    return {**{k: c[k] for k in ("video_id", "video_no", "title", "embeddable", "label", "chapter", "kind")},
            "candidate": c["id"], "start": round(start, 1), "end": round(end, 1),
            "card": _plain(clip.get("card") or c["chapter"] or c["label"])[:60],
            "why": _plain(clip.get("why"))[:240]}, note


def _plain(t) -> str:
    """No markdown, plain hyphens and spaces (gpt-oss likes U+2011 non-breaking hyphens)."""
    t = str(t or "").translate(str.maketrans({"\u2011": "-", "\u2010": "-", "\u202f": " ", "\u00a0": " "}))
    return t.replace("**", "").strip()


def _overlaps(a: dict, b: dict) -> bool:
    return a["video_id"] == b["video_id"] and a["start"] < b["end"] and b["start"] < a["end"]


def fallback(cands: list[dict]) -> list[dict]:
    """No LLM: strongest spans (main first), shown in course order."""
    best = sorted(cands, key=lambda c: (c["kind"] != "main", -c["peak"]))[:MAX_CLIPS]
    best.sort(key=lambda c: (c["video_no"], c["start"]))
    return [{"id": c["id"], "start": clock(c["start"]), "end": clock(c["end"]), "card": c["chapter"] or c["label"],
             "why": ""} for c in best]


def build_lesson(topic: str) -> dict:
    from .groq_client import GroqUnavailable, chat
    lang = question_language(topic)
    cands, m = candidates(topic)
    base = {"topic": topic, "language": lang, "low_confidence": m["low_confidence"], "model": None,
            "candidates": len(cands)}
    if len(cands) < 2:
        return {**base, "title": topic, "clips": [], "not_covered": True, "notes": [NOT_COVERED_LESSON]}

    title, raw_clips, notes = topic, None, []
    listing = "\n\n".join(
        f"{c['id']} [{c['kind']}] {c['label']}, \"{c['chapter']}\", {clock(c['start'])}-{clock(c['end'])} "
        f"({round((c['end'] - c['start']) / 60, 1)} min)\nExcerpt: {c['excerpt']}" for c in cands)
    try:
        system = SYSTEM.format(lo=MIN_CLIPS, hi=MAX_CLIPS, lang_rule=LANG_RULE[lang]) + (WEAK_RULE if m["low_confidence"] else "")
        raw = chat([{"role": "system", "content": system},
                    {"role": "user", "content": f"TOPIC: {topic}\n\nCANDIDATES:\n\n{listing}"}],
                   model=ANSWER_MODEL, json_mode=True, max_tokens=2500, reasoning_effort="low", purpose="lesson")
        data = json.loads(raw)
        if m["low_confidence"] and data.get("not_covered"):
            return {**base, "model": ANSWER_MODEL, "title": topic, "clips": [], "not_covered": True,
                    "notes": [NOT_COVERED_LESSON]}
        title, raw_clips = _plain(data.get("title") or topic)[:80], data.get("clips") or []
        base["model"] = ANSWER_MODEL
    except (GroqUnavailable, RuntimeError, json.JSONDecodeError, TypeError) as e:
        notes.append(f"Ordered by course order (no LLM: {type(e).__name__}).")
        raw_clips = fallback(cands)

    by_id = {c["id"]: c for c in cands}
    clips, stats = [], {"proposed": len(raw_clips), "kept": 0, "fixed": 0, "dropped": 0}
    for rc in raw_clips[:MAX_CLIPS]:
        clip, note = verify_clip(rc, by_id)
        if clip is None or any(_overlaps(clip, x) for x in clips):
            stats["dropped"] += 1
            continue
        stats["fixed" if note != "ok" else "kept"] += 1
        clips.append(clip)
    # top up to MIN_CLIPS with the strongest unused main spans, appended at the end (advanced side)
    for c in sorted(cands, key=lambda c: (c["kind"] != "main", -c["peak"])):
        if len(clips) >= MIN_CLIPS:
            break
        s, e = safe_window(c)
        extra = {**{k: c[k] for k in ("video_id", "video_no", "title", "embeddable", "label", "chapter", "kind")},
                 "candidate": c["id"], "start": round(s, 1), "end": round(e, 1), "card": c["chapter"] or c["label"], "why": ""}
        if not any(_overlaps(extra, x) for x in clips):
            clips.append(extra)
            stats["topped_up"] = stats.get("topped_up", 0) + 1
    if len(clips) < MIN_CLIPS:
        notes.append(f"Only {len(clips)} distinct clips found on this topic.")
    for i, c in enumerate(clips, 1):
        c["n"] = i
        c["youtube_url"] = f"https://www.youtube.com/watch?v={c['video_id']}&t={int(c['start'])}s"
    return {**base, "not_covered": False, "title": title, "clips": clips, "total_s": round(sum(c["end"] - c["start"] for c in clips)),
            "stats": stats, "notes": notes}
