"""Hybrid retrieval (dense + BM25, fused with RRF) and moment building.

A "moment" is one or more neighbouring chunk hits in the same video merged into a single
time range, with a short snippet (original + English). Snippets are deliberately short:
full transcripts are never returned.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

import numpy as np
from qdrant_client import models

from . import config, embeddings, transcripts
from .glossary import fix_terms
from .lang import question_language
from .store import DENSE, SPARSE, SPARSE_EN, client, has_sparse_en

Mode = Literal["hybrid", "dense", "sparse"]
SNIPPET_MAX_CHARS = 220


def _filter(video_id: str | None):
    if not video_id:
        return None
    return models.Filter(must=[models.FieldCondition(key="video_id", match=models.MatchValue(value=video_id))])


def sparse_vector_for(query: str, collection: str) -> str:
    """English questions search the English-only BM25; Roman Urdu ones keep the mixed BM25,
    whose Roman Urdu text is what their words ("kya farq hai") match."""
    if has_sparse_en(collection) and question_language(query) == "en":
        return SPARSE_EN
    return SPARSE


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
                             using=sparse_vector_for(query, collection), limit=k, query_filter=flt, with_payload=True)
    else:
        res = c.query_points(
            collection,
            prefetch=_hybrid_prefetch(query, dense_model, flt, collection=collection),
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=k, with_payload=True,
        )
    return [{**p.payload, "score": p.score, "rank": i + 1} for i, p in enumerate(res.points)]


# ---------------------------------------------------------------- diversity strategies
# Plain RRF often fills the top 5 with one video. These spread results across videos.

def _hybrid_prefetch(query: str, dense_model: str, flt=None, qvec=None, collection: str = config.COLLECTION):
    sq = embeddings.sparse_query(query)
    qvec = qvec if qvec is not None else embeddings.embed_query(query, dense_model)
    return [
        models.Prefetch(query=qvec, using=DENSE, limit=config.PREFETCH_K, filter=flt),
        models.Prefetch(query=models.SparseVector(indices=sq.indices.tolist(), values=sq.values.tolist()),
                        using=sparse_vector_for(query, collection), limit=config.PREFETCH_K, filter=flt),
    ]


def _unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    return v / (np.linalg.norm(v) or 1.0)


def top_dense_similarity(query: str, collection: str = config.COLLECTION,
                         dense_model: str = config.DENSE_MODEL, qvec=None) -> float:
    """Cosine of the single closest chunk (not the RRF score): the not-covered signal."""
    qvec = qvec if qvec is not None else embeddings.embed_query(query, dense_model)
    res = client().query_points(collection, query=qvec, using=DENSE, limit=1)
    return res.points[0].score if res.points else 0.0


def candidates(query: str, k: int = 30, collection: str = config.COLLECTION,
               dense_model: str = config.DENSE_MODEL, video_id: str | None = None,
               qvec=None) -> tuple[list[dict], np.ndarray]:
    """Hybrid (RRF) candidates with their dense vectors and dense cosine to the query."""
    qvec = qvec if qvec is not None else embeddings.embed_query(query, dense_model)
    res = client().query_points(collection, prefetch=_hybrid_prefetch(query, dense_model, _filter(video_id), qvec,
                                                                      collection),
                                query=models.FusionQuery(fusion=models.Fusion.RRF), limit=k,
                                with_payload=True, with_vectors=[DENSE])
    q = _unit(qvec)
    hits = []
    for i, p in enumerate(res.points):
        v = _unit(p.vector[DENSE])
        hits.append({**p.payload, "score": p.score, "rank": i + 1, "_vec": v, "cos": float(v @ q)})
    return hits, q


def cap_per_video(hits: list[dict], cap: int = 2, top: int = 5) -> list[dict]:
    """Keep RRF order, but at most `cap` chunks per video inside the first `top`."""
    head, deferred, count = [], [], {}
    for i, h in enumerate(hits):
        if len(head) >= top:
            return head + sorted(deferred + hits[i:], key=lambda x: x["rank"])
        if count.get(h["video_id"], 0) >= cap:
            deferred.append(h)
        else:
            head.append(h)
            count[h["video_id"]] = count.get(h["video_id"], 0) + 1
    return head + deferred


def mmr(hits: list[dict], lam: float = 0.5, k: int = 10) -> list[dict]:
    """Maximal Marginal Relevance (as in Video 13). Relevance = RRF score scaled to 0..1,
    redundancy = cosine between chunk vectors."""
    if not hits:
        return []
    scores = np.array([h["score"] for h in hits])
    rel = (scores - scores.min()) / ((scores.max() - scores.min()) or 1.0)
    vecs = np.stack([h["_vec"] for h in hits])
    chosen = [0]
    left = list(range(1, len(hits)))
    while left and len(chosen) < k:
        sim = (vecs[left] @ vecs[chosen].T).max(axis=1)
        best = int(np.argmax(lam * rel[left] - (1 - lam) * sim))
        chosen.append(left.pop(best))
    return [hits[i] for i in chosen]


def grouped(query: str, ratio: float = 0.85, per_video: int = 2, max_videos: int = 4, basis: str = "rrf",
            collection: str = config.COLLECTION, dense_model: str = config.DENSE_MODEL,
            video_id: str | None = None) -> list[dict]:
    """Best `per_video` chunks per video (Qdrant query_points_groups on video_id), keeping only videos
    whose best score is >= ratio x the top video's. basis: 'rrf' (fused score) or 'dense' (cosine)."""
    qvec = embeddings.embed_query(query, dense_model)
    res = client().query_points_groups(
        collection, group_by="video_id", group_size=per_video, limit=max_videos,
        prefetch=_hybrid_prefetch(query, dense_model, _filter(video_id), qvec, collection),
        query=models.FusionQuery(fusion=models.Fusion.RRF), with_payload=True, with_vectors=[DENSE])
    q = _unit(qvec)
    groups = []
    for g in res.groups:
        hs = [{**p.payload, "score": p.score, "cos": float(_unit(p.vector[DENSE]) @ q)} for p in g.hits]
        groups.append({"hits": hs, "rrf": max(h["score"] for h in hs), "dense": max(h["cos"] for h in hs)})
    if not groups:
        return []
    top = max(g[basis] for g in groups)
    out = [h for g in groups if g[basis] >= ratio * top for h in g["hits"]]
    for i, h in enumerate(out):
        h["rank"] = i + 1
    return out


# Product names that the transcripts (after the glossary fixes) spell as one word: never split these.
_KEEP_CAMEL = {"langchain", "langgraph", "llamaindex", "openai", "chatgpt", "youtube", "github", "huggingface",
               "langsmith", "fastapi", "javascript", "typescript", "pypdf", "chromadb"}
_CAMEL = re.compile(r"\b[A-Za-z]*[a-z][A-Z][A-Za-z]*\b")


def split_camel(query: str, mode: str = config.QUERY_CAMEL) -> str:
    """RecursiveCharacterTextSplitter -> recursive character text splitter (the teacher says it as words).
    mode: "split" replaces the word, "append" keeps it and adds the split form, "off" does nothing."""
    if mode == "off":
        return query

    def fix(m):
        w = m.group(0)
        if w.lower() in _KEEP_CAMEL:
            return w
        parts = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", w).lower()
        return parts if mode == "split" else f"{w} {parts}"
    return _CAMEL.sub(fix, query)


def find(query: str, k: int = 12, video_id: str | None = None, collection: str = config.COLLECTION,
         dense_model: str = config.DENSE_MODEL, floor: float | None = config.NOT_COVERED_FLOOR_EN,
         camel: str = config.QUERY_CAMEL) -> tuple[list[dict], dict]:
    """The app's retrieval: hybrid candidates (BM25 routed by language) -> MMR.

    Returns (hits, signal). signal["low_confidence"] is True when an English question's closest chunk
    (dense cosine, whole playlist) is under the floor. It is a hint only: results are still returned and
    the answer step decides whether the playlist covers the question. Roman Urdu questions are never
    flagged, because MiniLM scores them lower across the board.
    """
    q = split_camel(query, camel)
    qvec = embeddings.embed_query(q, dense_model)
    top = top_dense_similarity(q, collection, dense_model, qvec)
    low = floor is not None and question_language(query) == "en" and top < floor
    hits, _ = candidates(q, k=config.PREFETCH_K, collection=collection, dense_model=dense_model,
                         video_id=video_id, qvec=qvec)
    out = mmr(hits, lam=config.MMR_LAMBDA, k=k)
    hits = [{key: v for key, v in h.items() if key != "_vec"} | {"rank": i + 1} for i, h in enumerate(out)]
    return hits, {"low_confidence": low, "top_cos": round(top, 4)}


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


def search(query: str, top: int = 3, video_id: str | None = None) -> tuple[list[dict], dict]:
    """(moments, signal); signal["low_confidence"] marks weak matches (see find)."""
    hits, signal = find(query, k=12, video_id=video_id)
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
    return out, signal
