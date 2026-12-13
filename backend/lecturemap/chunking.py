"""~60 s windows with ~10 s overlap that never cross a YouTube chapter boundary."""
from __future__ import annotations

from . import config
from .glossary import fix_terms


def short_title(title: str) -> str:
    """'Vector Stores in LangChain | Generative AI ... | CampusX' -> 'Vector Stores in LangChain'."""
    return title.split("|")[0].strip()


def chapters_for(video: dict) -> list[dict]:
    chs = video.get("chapters") or []
    if chs:
        return chs
    return [{"title": "", "start": 0.0, "end": float(video["duration"] or 10**7)}]


def _windows(start: float, end: float) -> list[tuple[float, float]]:
    step = config.WINDOW_S - config.OVERLAP_S
    out, ws = [], start
    while ws < end:
        we = min(ws + config.WINDOW_S, end)
        if end - we < config.MIN_TAIL_S:  # fold a short tail into this window
            we = end
        out.append((ws, we))
        if we >= end:
            break
        ws += step
    return out


def chunk_video(video: dict, transcript: dict) -> list[dict]:
    lines = transcript["lines"]
    chunks: list[dict] = []
    for ch in chapters_for(video):
        ch_lines = [l for l in lines if ch["start"] <= l["start"] < ch["end"]]
        if not ch_lines:
            continue
        for ws, we in _windows(ch["start"], ch["end"]):
            win = [l for l in ch_lines if ws <= l["start"] < we]
            if not win:
                continue
            start = win[0]["start"]
            end = min(we, ch["end"], win[-1]["start"] + max(win[-1]["duration"], 1.0))
            hi = " ".join(l["text"] for l in win)
            roman = " ".join(l.get("roman", "") for l in win)
            en_parts = [l["en"] for l in win if l.get("en")]
            # YouTube's English lines can span two original lines (e.g. video 6), so a chunk
            # counts as translated once 40% of its lines carry English.
            en = fix_terms(" ".join(en_parts)) if len(en_parts) >= 0.4 * len(win) else None
            short = short_title(video["title"])
            prefix = f"{short} › {ch['title']}" if ch["title"] else short
            chunks.append({
                "video_id": video["video_id"],
                "video_no": video["video_no"],
                "title": video["title"],
                "chapter": ch["title"],
                "start": round(start, 2),
                "end": round(end, 2),
                "chunk_index": len(chunks),
                "prefix": prefix,
                "text_hi": hi,
                "text_roman": roman,
                "text_en": en,
            })
    return chunks


def embed_text(c: dict, mode: str = "mixed") -> str:
    """What the vector models see.

    mixed: prefix + English (if any) + Roman Urdu + original Hindi. The Roman line lets
           Roman-Urdu/Hinglish queries ("vector store kya hai") match by keyword.
    en:    prefix + English only (falls back to mixed for a chunk without English).
    """
    parts = [c["prefix"]]
    if c.get("text_en"):
        parts.append(c["text_en"])
        if mode == "en":
            return "\n".join(parts)
    if c.get("text_roman"):
        parts.append(c["text_roman"])
    parts.append(c["text_hi"])
    return "\n".join(parts)
