"""Hybrid retrieval (dense + BM25, fused with RRF) and moment building.

A "moment" is one or more neighbouring chunk hits in the same video merged into a single
time range, with a short snippet (original + English). Snippets are deliberately short:
full transcripts are never returned.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from qdrant_client import models

from . import config, embeddings, transcripts
from .glossary import fix_terms
from .store import DENSE, SPARSE, client

Mode = Literal["hybrid", "dense", "sparse"]
SNIPPET_MAX_CHARS = 220


def _filter(video_id: str | None):
    if not video_id:
        return None
    return models.Filter(must=[models.FieldCondition(key="video_id", match=models.MatchValue(value=video_id))])


def retrieve(query: str, k: int = 10, mode: Mode = "hybrid", video_id: str | None = None,
             collection: str = config.COLLECTION, dense_model: str = config.DENSE_MODEL) -> list[dict]:
    """Ranked chunk hits: [{...payload, score, rank}]. collection/dense_model let evals compare models."""
    flt = _filter(video_id)
    c = client()
    if mode == "dense":
        res = c.query_points(collection, query=embeddings.embed_query(query, dense_model), using=DENSE,
                             limit=k, query_filter=flt, with_payload=True)
    elif mode == "sparse":
        sq = embeddings.sparse_query(query)
        res = c.query_points(collection,
                             query=models.SparseVector(indices=sq.indices.tolist(), values=sq.values.tolist()),
                             using=SPARSE, limit=k, query_filter=flt, with_payload=True)
    else:
        sq = embeddings.sparse_query(query)
        res = c.query_points(
            collection,
            prefetch=[
                models.Prefetch(query=embeddings.embed_query(query, dense_model), using=DENSE,
                                limit=config.PREFETCH_K, filter=flt),
                models.Prefetch(query=models.SparseVector(indices=sq.indices.tolist(), values=sq.values.tolist()),
                                using=SPARSE, limit=config.PREFETCH_K, filter=flt),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=k, with_payload=True,
        )
    return [{**p.payload, "score": p.score, "rank": i + 1} for i, p in enumerate(res.points)]


def merge_hits(hits: list[dict], gap: float = config.MERGE_GAP_S) -> list[dict]:
    """Merge hits from the same video whose ranges touch (overlap or gap <= `gap` s).

    A merged moment keeps the best (lowest) rank and the max score of its parts, so the
    order of moments follows the order of their strongest chunk.
    """
    by_video: dict[str, list[dict]] = {}
    for h in hits:
        by_video.setdefault(h["video_id"], []).append(h)
    moments = []
    for vid, hs in by_video.items():
        hs.sort(key=lambda h: h["start"])
        cur = None
        for h in hs:
            if cur and h["start"] <= cur["end"] + gap:
                cur["end"] = max(cur["end"], h["end"])
                cur["chunks"].append(h)
                if h["rank"] < cur["rank"]:
                    cur.update(rank=h["rank"], best=h)
                cur["score"] = max(cur["score"], h["score"])
            else:
                cur = {"video_id": vid, "video_no": h["video_no"], "title": h["title"],
                       "chapter": h["chapter"], "start": h["start"], "end": h["end"],
                       "score": h["score"], "rank": h["rank"], "best": h, "chunks": [h]}
                moments.append(cur)
    moments.sort(key=lambda m: m["rank"])
    return moments


@lru_cache(maxsize=64)
def _lines(video_id: str) -> tuple:
    return tuple(transcripts.load(video_id)["lines"])


_TOKEN = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)


def _tokens(s: str) -> set[str]:
    return {t.lower() for t in _TOKEN.findall(s) if len(t) > 2}


def snippet(video_id: str, start: float, end: float, query: str, seconds: float = 14.0) -> dict:
    """Pick the ~14 s stretch inside [start, end] that best matches the query terms."""
    lines = [l for l in _lines(video_id) if start <= l["start"] < end]
    if not lines:
        return {"start": start, "text_roman": "", "text_en": None}
    q = _tokens(query)
    best_i, best_score = 0, -1
    for i, l in enumerate(lines):
        win = [x for x in lines[i:] if x["start"] < l["start"] + seconds]
        words = _tokens(" ".join(x["text"] + " " + x.get("roman", "") + " " + (x.get("en") or "") for x in win))
        score = len(q & words)
        if score > best_score:
            best_i, best_score = i, score
    first = lines[best_i]
    win = [x for x in lines[best_i:] if x["start"] < first["start"] + seconds]
    ens = [x["en"] for x in win if x.get("en")]
    # Devanagari is never sent to the client: the audience reads English / Roman Urdu.
    return {
        "start": first["start"],
        "text_roman": _clip(" ".join(x.get("roman", "") for x in win)),
        "text_en": _clip(fix_terms(" ".join(ens))) if ens else None,  # fixes terms split across lines
    }


def _clip(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= SNIPPET_MAX_CHARS else s[:SNIPPET_MAX_CHARS].rsplit(" ", 1)[0] + "…"


def search(query: str, top: int = 3, video_id: str | None = None, mode: Mode = "hybrid") -> list[dict]:
    hits = retrieve(query, k=12, mode=mode, video_id=video_id)
    out = []
    for m in merge_hits(hits)[:top]:
        sn = snippet(m["video_id"], m["start"], m["end"], query)
        out.append({
            "video_id": m["video_id"],
            "video_no": m["video_no"],
            "title": m["title"],
            "chapter": m["chapter"],
            "start": round(m["start"], 1),
            "end": round(m["end"], 1),
            "score": round(m["score"], 4),
            "snippet": sn,
            "chunk_ids": [c["chunk_index"] for c in m["chunks"]],
        })
    return out
