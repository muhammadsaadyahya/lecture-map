"""FastAPI app. Read-only: ingestion is a local CLI command, never an endpoint."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import config, search as search_mod, youtube
from .store import client

app = FastAPI(title="LectureMap")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    video_id: str | None = None
    top: int = Field(3, ge=1, le=10)


def _indexed_ids() -> set[str]:
    return {f.stem for f in config.TRANSCRIPTS.glob("*.json")}


@app.get("/health")
def health():
    try:
        n = client().count(config.COLLECTION).count
    except Exception as e:  # collection missing etc.
        return {"ok": False, "error": str(e)}
    return {"ok": True, "chunks": n, "dense_model": config.DENSE_MODEL,
            "groq": bool(config.GROQ_API_KEY)}


@app.get("/videos")
def videos():
    ids = _indexed_ids()
    return {
        "channel": {"name": config.CHANNEL_NAME, "url": config.CHANNEL_URL},
        "playlist_url": config.PLAYLIST_URL,
        "videos": [{k: v[k] for k in ("video_id", "video_no", "title", "duration", "embeddable", "chapters")}
                   | {"series_no": youtube.series_no(v["video_no"])}
                   | {"indexed": v["video_id"] in ids}
                   for v in youtube.playlist_meta()],
    }


@app.post("/search")
def search(body: SearchIn):
    if body.video_id and body.video_id not in _indexed_ids():
        raise HTTPException(404, "That video is not indexed yet.")
    meta = {v["video_id"]: v for v in youtube.playlist_meta()}
    moments, signal = search_mod.search(body.query, top=body.top, video_id=body.video_id)
    for m in moments:
        m["embeddable"] = meta[m["video_id"]]["embeddable"]
        m["series_no"] = youtube.series_no(m["video_no"])
        m["youtube_url"] = f"https://www.youtube.com/watch?v={m['video_id']}&t={int(m['start'])}s"
    # low_confidence: the closest chunk is a weak match, so the playlist may not cover this (a hint only)
    return {"query": body.query, "moments": moments, "low_confidence": signal["low_confidence"]}


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=300)
    video_id: str | None = None


@app.post("/ask")
def ask(body: AskIn):
    """Answer from retrieved chunks only; every cited timestamp is verified in code."""
    from .answer import ask as ask_mod
    from .groq_client import GroqUnavailable
    if body.video_id and body.video_id not in _indexed_ids():
        raise HTTPException(404, "That video is not indexed yet.")
    try:
        r = ask_mod(body.question, video_id=body.video_id)
    except GroqUnavailable:
        raise HTTPException(503, "Answers need GROQ_API_KEY in .env. Search still works.")
    except RuntimeError as e:
        if "rate-limited" in str(e):
            raise HTTPException(429, "The answer service is busy (free-tier limit). Try again in a minute.")
        raise HTTPException(502, "The answer service failed. Search results below still work.")
    meta = {v["video_id"]: v for v in youtube.playlist_meta()}
    for c in r["citations"]:
        c["embeddable"] = meta[c["video_id"]]["embeddable"]
        c["youtube_url"] = f"https://www.youtube.com/watch?v={c['video_id']}&t={int(c['start'])}s"
    r.pop("raw", None)  # model output before verification stays server-side
    return r


class TopicIn(BaseModel):
    topic: str = Field(min_length=2, max_length=120)


@app.post("/topic-map")
def topic_map(body: TopicIn):
    from .topic_map import topic_map as build
    m = build(body.topic)
    for v in m["videos"]:
        v["youtube_url"] = f"https://www.youtube.com/watch?v={v['video_id']}"
    return m


class LessonIn(BaseModel):
    topic: str = Field(min_length=2, max_length=120)


@app.post("/lesson")
def lesson(body: LessonIn):
    from .lesson import build_lesson
    try:
        return build_lesson(body.topic)
    except RuntimeError as e:
        raise HTTPException(429 if "rate" in str(e).lower() else 502, f"Could not build the lesson: {e}")


def _busy(e: Exception, what: str) -> HTTPException:
    if "limit" in str(e).lower():
        return HTTPException(429, "The summary service is busy (free-tier limit). Try again in a minute.")
    return HTTPException(502, f"Could not summarise {what} right now. Try again in a minute.")


@app.get("/summary/{video_id}")
def video_summary(video_id: str):
    """Per-video summaries are built by the local CLI (`summarize`); this endpoint only reads them."""
    from .summaries import load_summary
    s = load_summary(video_id)
    if not s:
        raise HTTPException(404, "No summary for this video yet.")
    out = {k: s[k] for k in ("video_id", "video_no", "label", "title", "duration", "model", "overview", "points")}
    out["embeddable"] = next(v["embeddable"] for v in youtube.playlist_meta() if v["video_id"] == video_id)
    return out


class TopicSummaryIn(BaseModel):
    topic: str = Field(min_length=2, max_length=120)


@app.post("/summary/topic")
def topic_summary(body: TopicSummaryIn):
    from .summaries import topic_summary as build
    try:
        r = build(body.topic)
    except RuntimeError as e:
        raise _busy(e, "this topic")
    meta = {v["video_id"]: v for v in youtube.playlist_meta()}
    for c in r["citations"]:
        c["embeddable"] = meta[c["video_id"]]["embeddable"]
        c["youtube_url"] = f"https://www.youtube.com/watch?v={c['video_id']}&t={int(c['start'])}s"
    return r


class RangeSummaryIn(BaseModel):
    video_id: str = Field(min_length=5, max_length=20)
    start: float = Field(ge=0)
    end: float = Field(gt=0)


@app.post("/summary/range")
def range_summary(body: RangeSummaryIn):
    from .summaries import range_summary as build
    if body.video_id not in _indexed_ids():
        raise HTTPException(404, "Unknown video.")
    try:
        return build(body.video_id, body.start, body.end)
    except (ValueError, LookupError) as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise _busy(e, "this part of the video")
