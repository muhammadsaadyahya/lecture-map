"""Summaries: per video (built once by the local CLI and cached), per topic, and per time range.

Per video, map-reduce:
  map    - the video is cut into ~10-minute parts; one Groq call per part lists its key points, each
           with the time of the transcript line it came from.
  reduce - one call turns the verified part points into a short overview + the 6-8 key points.
Every point is checked in code before it is kept:
  - its time must fall inside the part (snapped to the chunk that contains it), and
  - its key words must appear in that chunk or the next one (a cheap guard against invented points).
Reduce points must reuse the time of a verified map point and pass the same word check.

Topic summaries reuse the lesson candidates (topic-map spans) and the answer citation checker.
Time ranges up to RANGE_LLM_MAX_S get one call over the transcript of that range; longer ranges
reuse the cached per-video points inside the range (no call).
Summaries run on a smaller model than answers so they don't use up the answer model's daily quota.
"""
from __future__ import annotations

import json
import os
import re
import time
from functools import lru_cache

from . import config
from .answer import (LANG_RULE, NOT_COVERED, NOT_COVERED_TEXT, clock, label, normalise_citations, parse_clock,
                     verify_citations)
from .glossary import fix_terms
from .lang import question_language
from .romanize import romanize

SUMMARY_MODEL = os.getenv("SUMMARY_MODEL", "openai/gpt-oss-20b")
PROMPT_VERSION = 1
SUMMARIES = config.DATA / "summaries"
PART_S = 600            # ~10-minute parts
MIN_PART_S = 240        # a shorter tail joins the previous part
RANGE_LLM_MAX_S = 900   # ranges up to 15 min get their own call
TOLERANCE_S = 3.0
TOPIC_EXCERPT_WORDS = 140

MAP_SYSTEM = """You summarise one part of a lecture video (CampusX, "Generative AI using LangChain", taught in Hindi/Urdu). The transcript is an English machine translation; each line starts with its time.

List {lo}-{hi} key points this part teaches, in the order they come. Each point is one plain sentence (max 25 words) that uses only what the transcript says; keep class, function and tool names as written. Skip greetings, channel plugs, sponsor messages and repetition.
For each point, "t" is the time of the line where it is taught, copied exactly from the transcript.

Return JSON only: {{"points": [{{"t": "12:30", "point": "..."}}]}}"""

REDUCE_SYSTEM = """Below are the {n} key points (P1, P2, ...) of one lecture video, each with its time. Write:
- "overview": 2 sentences: what the video covers, and what a viewer can do after watching it.
- "points": choose only the {lo}-{hi} most useful points for someone deciding whether to watch (leave the rest out), in video order. For each, give its id and a one-sentence version (max 25 words) rewritten from that point without adding facts.

Return JSON only: {{"overview": "...", "points": [{{"id": "P3", "point": "..."}}]}} with at most {hi} points."""

TOPIC_SYSTEM = """You restate what a lecture playlist (CampusX, "Generative AI using LangChain") teaches about a TOPIC. You may ONLY restate the SOURCES. Each source is one moment in one video: a NOTE (a checked summary point) or an EXCERPT (English translation of the Hindi/Urdu transcript).

Return JSON: {{"points": [{{"source": "S3", "sentence": "..."}}]}} with {lo}-{hi} points, ordered from basics to advanced.
- Each point is ONE sentence that states only what its one cited source says at that moment. Reuse the NOTE's wording where you can.
- No general statements, no introductions or conclusions, no outside knowledge, and never combine facts from two sources in one sentence.
- Skip sources that are not about the TOPIC. If none are, return {{"points": []}}.
- {lang_rule}"""

_STOP = set("""about above after again also always because been before being below between both could does doing
down during each even every first from further going have having here into just know like look make many more most
much need only other over same says should show some such than that their them then there these they thing things
this those through under very want well were what when where which while will with within would your video part
lecture explains explained explain discusses discussed describes shows using used uses talks""".split())


def _words(t: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z][a-z0-9]+", t.lower()) if len(w) >= 4 and w not in _STOP}


def supported(point: str, text: str) -> bool:
    """At least two of the point's content words (or all, if it has fewer) appear in the text."""
    pw = _words(point)
    if not pw:
        return False
    return len(pw & _words(text)) >= min(2, len(pw))


@lru_cache(maxsize=32)
def _chunks(video_id: str) -> tuple:
    cs = json.loads((config.CHUNKS / f"{video_id}.json").read_text(encoding="utf-8"))
    cs.sort(key=lambda c: c["start"])
    out, prev_end = [], None
    for c in cs:
        words = (c.get("text_en") or "").split()
        if prev_end is not None and c["end"] > c["start"]:  # drop the ~10 s overlap with the previous chunk
            frac = max(0.0, prev_end - c["start"]) / (c["end"] - c["start"])
            words = words[round(frac * len(words)):]
        out.append({"start": float(c["start"]), "end": float(c["end"]), "chunk_index": c["chunk_index"],
                    "chapter": c.get("chapter", ""), "text": fix_terms(" ".join(words)),
                    "full": fix_terms(c.get("text_en") or "")})
        prev_end = c["end"]
    return tuple(out)


def parts(video_id: str) -> list[list[dict]]:
    """Consecutive chunks grouped into ~PART_S parts; a short tail joins the previous part."""
    groups: list[list[dict]] = []
    for c in _chunks(video_id):
        if not groups or c["start"] - groups[-1][0]["start"] >= PART_S:
            groups.append([])
        groups[-1].append(c)
    if len(groups) > 1 and groups[-1][-1]["end"] - groups[-1][0]["start"] < MIN_PART_S:
        groups[-2].extend(groups.pop())
    return groups


def _transcript(chunks: list[dict]) -> str:
    return "\n".join(f"[{clock(c['start'])}] {c['text']}" for c in chunks if c["text"])


def _point_range(seconds: float) -> tuple[int, int]:
    return (2, 4) if seconds < 300 else (3, 6)


_DASHES = str.maketrans({"\u2011": "-", "\u2010": "-", "\u202f": " ", "\u00a0": " "})


def _clean(t) -> str:
    return re.sub(r"\s+", " ", str(t or "").translate(_DASHES)).strip()


def verify_point(p: dict, chunks: list[dict]) -> tuple[dict | None, str]:
    """Snap the point's time to the chunk that contains it and check its words against that chunk + the next."""
    if not isinstance(p, dict):
        return None, "malformed point (no time)"
    text = _clean(p.get("point"))
    try:
        sec = parse_clock(str(p.get("t", "")).strip())
    except ValueError:
        return None, f"bad time {p.get('t')!r}"
    if not text:
        return None, "empty point"
    inside = [i for i, c in enumerate(chunks) if c["start"] - TOLERANCE_S <= sec <= c["end"] + TOLERANCE_S]
    if not inside:
        return None, f"time {p.get('t')} is outside this part"
    i = min(inside, key=lambda i: abs(chunks[i]["start"] - sec))
    window = " ".join(c["full"] for c in chunks[i:i + 2])
    if not supported(text, window):
        return None, f"words not found at {p.get('t')}"
    c = chunks[i]
    return {"t": c["start"], "clock": clock(c["start"]), "text": text, "chapter": c["chapter"]}, "ok"


def _call(system: str, user: str, purpose: str, max_tokens: int = 2000, effort: str = "low") -> dict:
    from .groq_client import chat
    return json.loads(chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                           model=SUMMARY_MODEL, json_mode=True, max_tokens=max_tokens,
                           # only reasoning models (gpt-oss) take reasoning_effort; Llama rejects it
                           reasoning_effort=effort if "gpt-oss" in SUMMARY_MODEL else None, purpose=purpose))


def summarise_chunks(chunks: list[dict], title: str, purpose: str) -> tuple[list[dict], dict]:
    lo, hi = _point_range(chunks[-1]["end"] - chunks[0]["start"])
    user = f"VIDEO: {title}\n\nTRANSCRIPT:\n{_transcript(chunks)}"
    try:
        data = _call(MAP_SYSTEM.format(lo=lo, hi=hi), user, purpose)
    except (RuntimeError, json.JSONDecodeError) as e:  # empty / invalid JSON: once more with more room
        if "json_validate_failed" not in str(e) and not isinstance(e, json.JSONDecodeError):
            raise
        try:
            data = _call(MAP_SYSTEM.format(lo=lo, hi=hi), user, purpose, max_tokens=5000)
        except (RuntimeError, json.JSONDecodeError) as e2:
            if "json_validate_failed" not in str(e2) and not isinstance(e2, json.JSONDecodeError):
                raise
            return [], {"proposed": 0, "kept": 0, "dropped": ["map call failed: invalid JSON twice"]}
    kept, dropped, seen = [], [], set()
    for p in data.get("points") or []:
        v, note = verify_point(p, chunks)
        if v is None or (v["t"], v["text"]) in seen:
            dropped.append(note if v is None else "duplicate")
            continue
        seen.add((v["t"], v["text"]))
        kept.append(v)
    kept.sort(key=lambda v: v["t"])
    return kept, {"proposed": len(data.get("points") or []), "kept": len(kept), "dropped": dropped}


def _meta(video_id: str) -> dict:
    from .youtube import playlist_meta
    return next(v for v in playlist_meta() if v["video_id"] == video_id)


def summary_path(video_id: str):
    return SUMMARIES / f"{video_id}.json"


def load_summary(video_id: str) -> dict | None:
    f = summary_path(video_id)
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def build_video_summary(video_id: str, force: bool = False) -> dict:
    """Map-reduce summary of one video, saved to data/summaries/. Re-uses a saved one of the same version."""
    old = load_summary(video_id)
    if old and not force and old.get("prompt_version") == PROMPT_VERSION and old.get("model") == SUMMARY_MODEL:
        return old
    v = _meta(video_id)
    out_parts, stats = [], {"map_calls": 0, "map_proposed": 0, "map_kept": 0, "map_dropped": []}
    for chunks in parts(video_id):
        pts, st = summarise_chunks(chunks, v["title"], purpose="summary-map")
        stats["map_calls"] += 1
        stats["map_proposed"] += st["proposed"]
        stats["map_kept"] += st["kept"]
        stats["map_dropped"] += [f"{clock(chunks[0]['start'])} part: {d}" for d in st["dropped"]]
        out_parts.append({"start": chunks[0]["start"], "end": chunks[-1]["end"], "points": pts})

    all_pts = [p for part in out_parts for p in part["points"]]
    overview, top, rstats = "", [], {"proposed": 0, "kept": 0, "dropped": []}
    if all_pts:
        listing = "\n".join(f"P{i} [{p['clock']}] {p['text']}" for i, p in enumerate(all_pts, 1))
        n = len(all_pts)
        lo, hi = (min(n, 4), min(n, 6)) if v["duration"] < 1500 else (min(n, 6), min(n, 8))
        prompt = (REDUCE_SYSTEM.format(lo=lo, hi=hi, n=n), f"VIDEO: {v['title']}\n\nPOINTS:\n{listing}")
        data = {}
        # gpt-oss can spend the whole budget reasoning and return empty JSON (HTTP 400 json_validate_failed):
        # retry with more room and less reasoning; if that fails too, fall back to the part points below
        for effort, budget in (("medium", 4000), ("low", 8000)):
            try:
                data = _call(*prompt, "summary-reduce", effort=effort, max_tokens=budget)
                break
            except (RuntimeError, json.JSONDecodeError) as e:
                if "json_validate_failed" not in str(e) and not isinstance(e, json.JSONDecodeError):
                    raise
                rstats["dropped"].append(f"reduce call failed ({effort}): invalid JSON")
        overview = _clean(data.get("overview"))
        chunk_text = {c["start"]: c["full"] for c in _chunks(video_id)}
        starts = sorted(chunk_text)
        for p in data.get("points") or []:
            rstats["proposed"] += 1
            if not isinstance(p, dict):
                rstats["dropped"].append("malformed point")
                continue
            m = re.fullmatch(r"P?(\d+)", str(p.get("id", "")).strip(), re.I)
            src = all_pts[int(m.group(1)) - 1] if m and 1 <= int(m.group(1)) <= n else None
            text = _clean(p.get("point"))
            if src is None or not text:
                rstats["dropped"].append(f"unknown point id {p.get('id')!r}")
                continue
            i = starts.index(src["t"])
            window = " ".join(chunk_text[t] for t in starts[i:i + 2]) + " " + src["text"]
            if not supported(text, window):
                rstats["dropped"].append(f"words not found at {src['clock']}")
            elif all(x["t"] != src["t"] for x in top):
                top.append({**src, "text": text})
        top.sort(key=lambda p: p["t"])
        if len(top) > hi:  # model ignored the count: keep an even spread across the video
            step = len(top) / hi
            top = [top[int(k * step)] for k in range(hi)]
            rstats["capped"] = True
        rstats["kept"] = len(top)
        if len(top) < min(3, n):  # reduce failed: fall back to the first verified point of each part
            top = [part["points"][0] for part in out_parts if part["points"]][:hi]
            rstats["fallback"] = True
    out = {"video_id": video_id, "video_no": v["video_no"], "label": label(v["video_no"]), "title": v["title"],
           "duration": v["duration"], "model": SUMMARY_MODEL, "prompt_version": PROMPT_VERSION,
           "created": time.strftime("%Y-%m-%d %H:%M"), "overview": overview, "points": top, "parts": out_parts,
           "stats": {**stats, "reduce": rstats}}
    SUMMARIES.mkdir(parents=True, exist_ok=True)
    summary_path(video_id).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def range_summary(video_id: str, start: float, end: float) -> dict:
    v = _meta(video_id)
    start, end = max(0.0, start), min(float(v["duration"]), end)
    if end - start < 30:
        raise ValueError("Pick a range of at least 30 seconds.")
    base = {"video_id": video_id, "label": label(v["video_no"]), "title": v["title"], "start": start, "end": end}
    if end - start <= RANGE_LLM_MAX_S:
        chunks = [c for c in _chunks(video_id) if c["end"] > start + 5 and c["start"] < end - 5]
        pts, st = summarise_chunks(chunks, v["title"], purpose="summary-range")
        pts = [p for p in pts if start - 60 <= p["t"] < end]
        return {**base, "source": "transcript", "model": SUMMARY_MODEL, "points": pts, "stats": st}
    s = load_summary(video_id)
    if not s:
        raise LookupError("This video's summary hasn't been built yet; pick a range of 15 minutes or less.")
    pts = [p for part in s["parts"] for p in part["points"] if start <= p["t"] < end]
    return {**base, "source": "video summary", "model": s["model"], "points": pts}


def _span_excerpt(c: dict) -> tuple[str, float, float]:
    """Up to TOPIC_EXCERPT_WORDS of transcript from the span's strongest chunk on, and the time range those words
    actually cover. Sources carry this range (not the whole span), so a citation lands where its content is."""
    cs = [x for x in _chunks(c["video_id"]) if c["start"] - 1 <= x["start"] <= c["end"]]
    if not cs:
        return c["excerpt"], c["peak_start"], min(c["end"], c["peak_start"] + 60)
    i = min(range(len(cs)), key=lambda i: abs(cs[i]["start"] - c["peak_start"]))
    words, end = [], cs[i]["end"]
    for x in cs[i:i + 3]:
        if len(words) >= TOPIC_EXCERPT_WORDS:
            break
        words += x["text"].split()
        end = x["end"]
    text = " ".join(words[:TOPIC_EXCERPT_WORDS]) + (" …" if len(words) > TOPIC_EXCERPT_WORDS else "")
    return text, cs[i]["start"], end


TOPIC_COVERAGE = 0.5  # share of a sentence's content words that must appear at the cited moment
TOPIC_MAX_SOURCES = 28


def _coverage(sentence: str, text: str) -> float:
    w = _words(sentence)
    return len(w & _words(text)) / len(w) if w else 0.0


def _sentences(t: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z])", t) if x.strip()]


def topic_sources(topic: str) -> tuple[list[dict], dict]:
    """The moments a topic summary may cite: the verified per-video summary points inside each topic-map span, plus
    the span's transcript excerpt. Each carries the transcript at its moment, which every sentence is checked against."""
    from .lesson import candidates
    cands, m = candidates(topic)
    out = []
    for c in cands:
        cs = _chunks(c["video_id"])
        starts = [x["start"] for x in cs]

        def at(t: float) -> tuple[dict, str]:
            i = max(0, min(range(len(cs)), key=lambda i: abs(starts[i] - t)))
            return cs[i], " ".join(x["full"] for x in cs[i:i + 2])

        base = {"label": c["label"], "video_id": c["video_id"], "video_no": c["video_no"], "title": c["title"]}
        s = load_summary(c["video_id"])
        for part in (s or {}).get("parts", []):
            for p in part["points"]:
                if c["start"] - 30 <= p["t"] <= c["end"]:
                    ch, window = at(p["t"])
                    out.append({**base, "kind": "NOTE", "start": ch["start"], "end": ch["end"], "chapter": ch["chapter"],
                                "chunk_index": f"{c['video_id']}@{ch['start']}", "text": p["text"],
                                "check": p["text"] + " " + window})
        text, start, end = _span_excerpt(c)
        ch, window = at(start)
        out.append({**base, "kind": "EXCERPT", "start": start, "end": end, "chapter": c["chapter"],
                    "chunk_index": f"{c['video_id']}@{ch['start']}", "text": text, "check": text + " " + window})
    seen, uniq = set(), []
    for x in sorted(out, key=lambda x: (x["video_no"], x["start"], x["kind"] != "NOTE")):
        if (x["video_id"], x["start"], x["text"]) not in seen:
            seen.add((x["video_id"], x["start"], x["text"]))
            uniq.append(x)
    notes = [x for x in uniq if x["kind"] == "NOTE"]
    excerpts = [x for x in uniq if x["kind"] == "EXCERPT"]
    uniq = sorted(notes[:TOPIC_MAX_SOURCES - len(excerpts)] + excerpts, key=lambda x: (x["video_no"], x["start"]))
    for i, x in enumerate(uniq, 1):
        x["id"] = f"S{i}"
    return uniq, m


def topic_summary(topic: str) -> dict:
    """Summary of a topic across the playlist, built only by restating cited moments. Code keeps a sentence only if
    it cites a real source and most of its content words are found at that moment; everything else is dropped."""
    lang = question_language(topic)
    sources, m = topic_sources(topic)
    base = {"topic": topic, "language": lang, "low_confidence": m["low_confidence"], "model": SUMMARY_MODEL,
            "method": "restated cited moments"}
    refuse = {**base, "summary": NOT_COVERED_TEXT[lang], "not_covered": True, "citations": [], "points": []}
    if not sources:
        return refuse
    by_id = {x["id"]: x for x in sources}
    listing = "\n\n".join(f"{x['id']} {x['kind']} [{x['label']} @ {clock(x['start'])}] ({x['chapter']})\n{x['text']}"
                           for x in sources)
    data = _call(TOPIC_SYSTEM.format(lo=4, hi=7, lang_rule=LANG_RULE[lang]),
                 f"SOURCES:\n\n{listing}\n\nTOPIC: {topic}", "summary-topic", max_tokens=4000, effort="medium")
    stats = {"sources": len(sources), "proposed": 0, "kept": 0, "dropped": []}
    citations, points, index = [], [], {}
    for p in data.get("points") or []:
        if not isinstance(p, dict):
            stats["dropped"].append("malformed point")
            continue
        src = by_id.get(str(p.get("source", "")).strip().strip("[]"))
        text = _clean(p.get("sentence")).replace("**", "").replace("`", "")
        if re.search(r"[\u0900-\u097f]", text):
            text = romanize(text)
        for sent in _sentences(text):
            stats["proposed"] += 1
            if src is None:
                stats["dropped"].append(f"no valid citation: {sent[:60]}")
                continue
            cov = _coverage(sent, src["check"])
            if lang == "en" and cov < TOPIC_COVERAGE or not supported(sent, src["check"]):
                stats["dropped"].append(f"not said at {src['label']} {clock(src['start'])} ({cov:.0%}): {sent[:60]}")
                continue
            if any(q["text"] == sent for q in points):
                continue
            key = (src["video_id"], src["start"])
            if key not in index:
                index[key] = len(citations) + 1
                citations.append({"n": index[key], "label": src["label"], "video_id": src["video_id"],
                                  "video_no": src["video_no"], "title": src["title"], "chapter": src["chapter"],
                                  "start": src["start"], "chunk_start": src["start"], "end": src["end"]})
            points.append({"text": sent, "n": index[key], "kind": src["kind"]})
    stats["kept"] = len(points)
    if not points:
        return {**refuse, "stats": stats}
    summary = "\n".join(f"- {q['text']} [[{q['n']}]]" for q in points)
    return {**base, "summary": summary, "not_covered": False, "citations": citations, "points": points, "stats": stats}
