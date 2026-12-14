"""Grounded answers: Groq answers ONLY from retrieved chunks, and every timestamp it cites
is verified in code against the chunks it was given. Unverifiable citations are dropped.

Citation protocol: each source is shown to the model as  [Video 12 @ 27:44-28:44]  and the
model must cite as  [Video 12 @ 27:44]  (any time inside a source's range is allowed).
The answer text returned to the client uses markers [[n]] that index `citations`.
"""
from __future__ import annotations

import json
import os
import re

from . import search as search_mod
from .glossary import fix_terms
from .lang import question_language  # noqa: F401  (re-exported for callers/tests)
from .groq_client import chat
from .romanize import romanize

ANSWER_MODEL = os.getenv("ANSWER_MODEL", "openai/gpt-oss-120b")
N_SOURCES = 6
SOURCE_WORDS = 170  # trim each chunk's English to fit the 8k tokens/minute limit
TOLERANCE_S = 3.0
NOT_COVERED = "NOT_COVERED"
NOT_COVERED_TEXT = {
    "en": "This isn't covered in this playlist.",
    "ur": "Yeh topic is playlist mein cover nahi hua.",
}


def label(video_no: int) -> str:
    """Unique, human label used in prompts and citations (CampusX numbering)."""
    if 3 <= video_no <= 20:
        return f"Video {video_no - 2}"
    return f"Intro {video_no}" if video_no <= 2 else "Bonus"


def clock(s: float) -> str:
    s = int(s)
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def parse_clock(t: str) -> float:
    parts = [int(p) for p in t.split(":")]
    v = 0
    for p in parts:
        v = v * 60 + p
    return float(v)




SYSTEM = """You answer questions about a Hindi/Urdu lecture playlist (CampusX, "Generative AI using LangChain") using ONLY the transcript excerpts given as SOURCES.

Rules:
- Use only facts stated in the SOURCES. No outside knowledge, no guessing.
- After each sentence or point, cite the source it came from exactly like [Video 12 @ 27:44], copying a label and a time from the SOURCES list. Never invent labels or times.
- If the SOURCES do not answer the question, reply with exactly: NOT_COVERED
- {lang_rule}
- Keep it short: 2-5 sentences, or a few bullet points. Plain text, no headings."""

MENTION_LEAD = {
    "en": "The playlist doesn't explain this, but it's mentioned at",
    "ur": "Playlist mein yeh explain nahi kiya gaya, lekin iska zikr yahan hai:",
}

MENTION_SYSTEM = """The SOURCES below are lecture transcript excerpts that do not explain the QUESTION. Check whether they at least mention the specific thing the question is about.

1. "subject": the specific thing the question asks about, in 1-4 words as it would be written in text (e.g. "computer vision", "Kubernetes").
2. "mentions": the SOURCES that literally name that subject. A different tool, feature or term that only shares a word with it does not count (a sentence about Docker is not a mention of Kubernetes). For each, copy its label and start time exactly as written in the SOURCES list, and say in a few words what is said there.{lang_note}

Return JSON only: {{"subject": "...", "mentions": [{{"source": "Video 3 @ 58:26", "what": "..."}}]}} (an empty list if none)."""

LANG_RULE = {
    "en": "Answer in clear English.",
    "ur": "The question is in Roman Urdu: answer in Roman Urdu (Urdu written in Latin letters, like 'retriever query ke liye relevant documents laata hai'). Keep technical terms in English. Never use Urdu or Devanagari script.",
}


def build_sources(hits: list[dict]) -> list[dict]:
    """Pick N distinct chunks (best first) and label them for the prompt."""
    out, seen = [], set()
    for h in hits:
        key = (h["video_id"], h["chunk_index"])
        if key in seen:
            continue
        seen.add(key)
        text = h.get("text_en") or h.get("text_roman") or ""
        words = text.split()
        if len(words) > SOURCE_WORDS:
            text = " ".join(words[:SOURCE_WORDS]) + " …"
        out.append({**h, "label": label(h["video_no"]), "text": fix_terms(text)})
        if len(out) == N_SOURCES:
            break
    return out


def format_sources(sources: list[dict]) -> str:
    return "\n\n".join(
        f"[{s['label']} @ {clock(s['start'])}-{clock(s['end'])}] ({s['prefix']})\n{s['text']}" for s in sources
    )


_CITE_GROUP = re.compile(r"\[([^\[\]]*?@[^\[\]]*?)\]")
_CITE_ONE = re.compile(r"(Video\s+\d+|Intro\s+\d|Bonus)\s*@\s*(\d{1,3}:\d{2}(?::\d{2})?)", re.I)


_BOLD_CITE = re.compile(r"\*\*\s*((?:Video\s+\d+|Intro\s+\d|Bonus)\s*@\s*\d{1,3}:\d{2}[^*\n]*?)\s*\*\*", re.I)
_NO_NUMBER = re.compile(r"\[\s*Video\s+(\d{1,3}:\d{2}(?::\d{2})?)([^\[\]]*)\]", re.I)


def normalise_citations(text: str, sources: list[dict]) -> str:
    """Repair citation formatting slips before verification (verification still checks every time):
    - non-breaking hyphens / narrow spaces -> plain ones
    - **Bonus @ 42:01-43:01** (bold, no brackets) -> [Bonus @ 42:01-43:01]
    - [Video 32:51-33:50] (number missing) -> [Video N @ 32:51] only if exactly one source contains that time
    """
    text = text.translate(str.maketrans({"\u2011": "-", "\u2010": "-", "\u202f": " ", "\u00a0": " "}))
    text = _BOLD_CITE.sub(lambda m: f"[{m.group(1).strip()}]", text)

    def fix(m):
        sec = parse_clock(m.group(1))
        fits = {s["label"] for s in sources if s["start"] - TOLERANCE_S <= sec <= s["end"] + TOLERANCE_S}
        return f"[{fits.pop()} @ {m.group(1)}]" if len(fits) == 1 else m.group(0)
    return _NO_NUMBER.sub(fix, text)


def verify_citations(text: str, sources: list[dict]) -> tuple[str, list[dict], dict]:
    """Replace each valid citation with [[n]]; drop invalid ones. Returns (text, citations, stats)."""
    citations: list[dict] = []
    index: dict[tuple, int] = {}
    stats = {"cited": 0, "valid": 0, "dropped": 0, "dropped_items": []}

    def resolve(lab: str, t: str):
        lab = re.sub(r"\s+", " ", lab.strip()).title()
        sec = parse_clock(t)
        # chunks overlap by ~10 s: prefer the containing chunk whose start is nearest the cited time
        fits = [s for s in sources
                if s["label"].lower() == lab.lower() and s["start"] - TOLERANCE_S <= sec <= s["end"] + TOLERANCE_S]
        if not fits:
            return None, sec
        return min(fits, key=lambda s: abs(s["start"] - sec)), sec

    def repl(m: re.Match) -> str:
        pieces = _CITE_ONE.findall(m.group(1))
        if not pieces:  # bracket with '@' but no parseable citation: treat as one bad citation
            stats["cited"] += 1
            stats["dropped"] += 1
            stats["dropped_items"].append(m.group(0))
            return ""
        marks = []
        for lab, t in pieces:
            stats["cited"] += 1
            src, sec = resolve(lab, t)
            if src is None:
                stats["dropped"] += 1
                stats["dropped_items"].append(f"{lab} @ {t}")
                continue
            stats["valid"] += 1
            key = (src["video_id"], src["chunk_index"])
            if key not in index:
                index[key] = len(citations) + 1
                citations.append({
                    "n": index[key], "label": src["label"], "video_id": src["video_id"],
                    "video_no": src["video_no"], "title": src["title"], "chapter": src["chapter"],
                    "start": max(0.0, min(sec, src["end"])), "chunk_start": src["start"], "end": src["end"],
                })
            marks.append(f"[[{index[key]}]]")
        return "".join(dict.fromkeys(marks))

    out = _CITE_GROUP.sub(repl, text)
    out = re.sub(r"(\[\[\d+\]\])(?:\s*\1)+", r"\1", out)  # [[1]][[1]] -> [[1]]
    out = re.sub(r"[ \t]+([.,;:])", r"\1", out)
    out = re.sub(r"[ \t]{2,}", " ", out).strip()
    return out, citations, stats


def _norm(t: str) -> str:
    return re.sub(r"[\s\-_]+", " ", t.lower()).strip()


def mentions(question: str, sources: list[dict], lang: str) -> str | None:
    """For a question the sources don't explain: find excerpts that name its subject.

    The LLM proposes a subject and the excerpts that mention it; code keeps a mention only if its
    excerpt literally contains the subject phrase (so a 'SQL databases chain' is not a mention of a
    'text-to-SQL agent'), then writes the reply itself so the citation format is fixed.
    Returns the reply text with [label @ time] citations, or None if nothing qualifies.
    """
    note = " Write the 'what' notes in Roman Urdu." if lang == "ur" else ""
    try:
        data = json.loads(chat(
            [{"role": "system", "content": MENTION_SYSTEM.format(lang_note=note)},
             {"role": "user", "content": f"SOURCES:\n\n{format_sources(sources)}\n\nQUESTION: {question}"}],
            model=ANSWER_MODEL, json_mode=True, max_tokens=3000, reasoning_effort="medium", purpose="mentions"))
    except (json.JSONDecodeError, RuntimeError):
        return None
    subject = _norm(str(data.get("subject") or ""))
    if len(subject) < 3:
        return None
    parts, seen = [], set()
    for m in data.get("mentions") or []:
        hit = _CITE_ONE.search(str(m.get("source", "")).translate(str.maketrans({"\u2011": "-", "\u202f": " "})))
        if not hit:
            continue
        lab, sec = hit.group(1).strip().title(), parse_clock(hit.group(2))
        src = next((x for x in sources if x["label"].lower() == lab.lower()
                    and x["start"] - TOLERANCE_S <= sec <= x["end"] + TOLERANCE_S), None)
        if not src or subject not in _norm(src["text"]) or (src["video_id"], src["chunk_index"]) in seen:
            continue
        seen.add((src["video_id"], src["chunk_index"]))
        what = re.sub(r"[\[\]]", "", str(m.get("what") or "")).strip()
        parts.append(f"[{src['label']} @ {clock(src['start'])}]" + (f" ({what})" if what else ""))
    if not parts:
        return None
    return f"{MENTION_LEAD[lang]} " + ("; ".join(parts) if lang == "ur" else ", and ".join(parts) if len(parts) == 2
                                       else "; ".join(parts)) + "."


def ask(question: str, video_id: str | None = None, with_contexts: bool = False) -> dict:
    """with_contexts=True adds the source excerpts the LLM saw (evals only: the API never sends them)."""
    lang = question_language(question)
    hits, signal = search_mod.find(question, k=12, video_id=video_id)
    sources = build_sources(hits)
    base = {"question": question, "language": lang, "model": ANSWER_MODEL, **signal,
            "sources": [{k: s[k] for k in ("label", "video_id", "video_no", "start", "end", "chapter")} for s in sources]}
    if with_contexts:
        base["contexts"] = [f"[{s['label']} @ {clock(s['start'])}-{clock(s['end'])}] {s['text']}" for s in sources]
    if not sources:
        return {**base, "answer": NOT_COVERED_TEXT[lang], "not_covered": True, "citations": [],
                "stats": {"cited": 0, "valid": 0, "dropped": 0, "dropped_items": []}}

    msgs = [{"role": "system", "content": SYSTEM.format(lang_rule=LANG_RULE[lang])},
            {"role": "user", "content": f"SOURCES:\n\n{format_sources(sources)}\n\nQUESTION: {question}"}]
    raw = chat(msgs, model=ANSWER_MODEL, max_tokens=1500, reasoning_effort="low", purpose="answer").strip()
    if raw.upper().startswith(NOT_COVERED) or not raw:
        # Not explained. Is it at least mentioned? Separate step, checked in code (see mentions()).
        raw = mentions(question, sources, lang) or raw

    # gpt-oss often cites with full-width brackets 【Video 12 @ 27:44】; normalise before checking
    raw = raw.translate(str.maketrans({"【": "[", "】": "]", "［": "[", "］": "]", "：": ":", "–": "-", "—": "-"}))
    if raw.upper().startswith(NOT_COVERED) or not raw:
        return {**base, "answer": NOT_COVERED_TEXT[lang], "not_covered": True, "citations": [],
                "stats": {"cited": 0, "valid": 0, "dropped": 0, "dropped_items": []}, "raw": raw}

    raw = normalise_citations(raw, sources)
    if re.search(r"[ऀ-ॿ]", raw):  # audience can't read Devanagari
        raw = romanize(raw)
    text, citations, stats = verify_citations(raw, sources)
    if not citations:  # nothing verifiable: refuse rather than show an ungrounded answer
        return {**base, "answer": NOT_COVERED_TEXT[lang], "not_covered": True, "citations": [],
                "stats": stats, "raw": raw}
    mentions_only = text.lower().startswith(MENTION_LEAD[lang].lower()[:30])
    return {**base, "answer": text, "not_covered": False, "mentions_only": mentions_only,
            "citations": citations, "stats": stats, "raw": raw}
