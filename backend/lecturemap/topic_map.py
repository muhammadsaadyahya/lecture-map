"""Topic map: where a topic comes up across the whole playlist.

Every chunk gets a strength in 0..1 for the topic:
  dense  : cosine to the topic, rescaled per query so the median chunk is 0 and the best chunk is 1
  bm25   : BM25 score (language-routed, as in search) scaled by the best BM25 hit; 0 outside the top 150
  strength = 0.75 dense + 0.25 bm25
Neighbouring strong chunks merge into spans. A span is a "main explanation" if it lasts long enough
(several minutes on the topic) or is a strong hit inside a chapter named after the topic; otherwise
it is a "quick mention".
"""
from __future__ import annotations

import re
from functools import lru_cache

import numpy as np
from qdrant_client import models

from . import config, embeddings, youtube
from .lang import question_language
from .search import snippet, sparse_vector_for, split_camel
from .store import DENSE, client

DENSE_WEIGHT = 0.75
HOT = 0.55            # chunk strength that counts as "the topic is here"
MAIN_MIN_S = 150      # a span this long is a main explanation (about 3 consecutive chunks)
MAIN_CHAPTER_PEAK = 0.85
GAP_S = 60           # merge strong chunks separated by up to one weaker chunk
MAX_SPANS_PER_VIDEO = 3
SHOW_MIN = 0.15       # weaker chunks are left out of the bar (drawn as blank)


@lru_cache(maxsize=2)
def _chunks(collection: str = config.COLLECTION) -> tuple[list[dict], np.ndarray]:
    """All chunk payloads (without text) and unit dense vectors, loaded once per process."""
    pts, off = [], None
    while True:
        got, off = client().scroll(collection, limit=512, offset=off, with_payload=True, with_vectors=[DENSE])
        pts += got
        if off is None:
            break
    pts.sort(key=lambda p: (p.payload["video_no"], p.payload["start"]))
    meta = [{k: p.payload[k] for k in ("video_id", "video_no", "chapter", "start", "end", "chunk_index")} | {"id": p.id}
            for p in pts]
    vecs = np.asarray([p.vector[DENSE] for p in pts], dtype=np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    return meta, vecs


def strengths(topic: str, collection: str = config.COLLECTION,
              dense_model: str = config.DENSE_MODEL) -> tuple[list[dict], np.ndarray, float]:
    meta, vecs = _chunks(collection)
    q = split_camel(topic)
    qv = np.asarray(embeddings.embed_query(q, dense_model), dtype=np.float32)
    cos = vecs @ (qv / np.linalg.norm(qv))
    base, top = float(np.median(cos)), float(cos.max())
    dense = np.clip((cos - base) / max(top - base, 1e-6), 0, 1)
    sq = embeddings.sparse_query(q)
    res = client().query_points(collection, query=models.SparseVector(indices=sq.indices.tolist(), values=sq.values.tolist()),
                                using=sparse_vector_for(q, collection), limit=150)
    bm = np.zeros(len(meta), dtype=np.float32)
    if res.points:
        pos = {m["id"]: i for i, m in enumerate(meta)}
        best = res.points[0].score or 1.0
        for p in res.points:
            if p.id in pos:
                bm[pos[p.id]] = p.score / best
    return meta, DENSE_WEIGHT * dense + (1 - DENSE_WEIGHT) * bm, top


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", s.lower())} - {"the", "and", "what", "how", "kya", "hai", "with"}


def topic_map(topic: str, collection: str = config.COLLECTION, dense_model: str = config.DENSE_MODEL) -> dict:
    meta, s, top_cos = strengths(topic, collection, dense_model)
    topic_words = _words(split_camel(topic, "split"))
    videos = {v["video_id"]: v for v in youtube.playlist_meta()}
    by_video: dict[str, list[int]] = {}
    for i, m in enumerate(meta):
        by_video.setdefault(m["video_id"], []).append(i)

    out = []
    for vid, idx in by_video.items():
        v = videos[vid]
        segments = [{"start": round(meta[i]["start"], 1), "end": round(meta[i]["end"], 1), "s": round(float(s[i]), 2)}
                    for i in idx if s[i] >= SHOW_MIN]
        spans, cur = [], None
        for i in idx:
            m = meta[i]
            if s[i] < HOT:
                continue
            if cur and m["start"] <= cur["end"] + GAP_S:
                cur["end"] = max(cur["end"], m["end"])
                if s[i] > cur["peak"]:
                    cur.update(peak=float(s[i]), chapter=m["chapter"], peak_start=m["start"])
            else:
                cur = {"start": m["start"], "end": m["end"], "peak": float(s[i]), "chapter": m["chapter"],
                       "peak_start": m["start"]}
                spans.append(cur)
        for sp in spans:
            named = bool(topic_words & _words(sp["chapter"] or ""))
            long_enough = sp["end"] - sp["start"] >= MAIN_MIN_S
            sp["kind"] = "main" if long_enough or (named and sp["peak"] >= MAIN_CHAPTER_PEAK) else "mention"
        spans = sorted(spans, key=lambda x: -x["peak"])[:MAX_SPANS_PER_VIDEO]
        for sp in spans:
            sn = snippet(vid, sp["start"], sp["end"], topic)
            sp.update(start=round(sp["start"], 1), end=round(sp["end"], 1), peak=round(sp["peak"], 2),
                      snippet_en=sn["text_en"], snippet_start=sn["start"])
            sp["peak_start"] = round(sp["peak_start"], 1)
        spans.sort(key=lambda x: x["start"])
        out.append({
            "video_id": vid, "video_no": v["video_no"], "series_no": youtube.series_no(v["video_no"]),
            "title": v["title"], "duration": v["duration"], "embeddable": v["embeddable"],
            "best": round(float(s[idx].max()), 2), "segments": segments, "spans": spans,
        })
    out.sort(key=lambda x: x["video_no"])
    low = question_language(topic) == "en" and top_cos < config.NOT_COVERED_FLOOR_EN
    return {"topic": topic, "low_confidence": low, "videos": out,
            "counts": {"main": sum(sp["kind"] == "main" for v in out for sp in v["spans"]),
                       "mention": sum(sp["kind"] == "mention" for v in out for sp in v["spans"])}}
