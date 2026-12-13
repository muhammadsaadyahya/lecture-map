"""Qdrant: one collection, named dense + sparse vectors, payload indexes on video_id/start."""
from __future__ import annotations

import atexit
import uuid
from functools import lru_cache

from qdrant_client import QdrantClient, models

from . import config, embeddings
from .chunking import embed_text

DENSE = "dense"
SPARSE = "bm25"        # BM25 over English + Roman Urdu + Hindi (Roman Urdu questions)
SPARSE_EN = "bm25_en"  # BM25 over English only (English questions); absent in older eval collections


@lru_cache(maxsize=1)
def client() -> QdrantClient:
    if config.QDRANT_URL:
        c = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY)
    else:
        c = QdrantClient(path=str(config.QDRANT_PATH))
    atexit.register(c.close)
    return c


def ensure_collection(dense_model: str = config.DENSE_MODEL, recreate: bool = False,
                      collection: str = config.COLLECTION, routed: bool = True) -> None:
    c = client()
    if c.collection_exists(collection):
        if not recreate:
            return
        c.delete_collection(collection)
    c.create_collection(
        collection,
        vectors_config={DENSE: models.VectorParams(
            size=embeddings.DENSE_DIMS[dense_model], distance=models.Distance.COSINE)},
        sparse_vectors_config={name: models.SparseVectorParams(modifier=models.Modifier.IDF)
                               for name in ((SPARSE, SPARSE_EN) if routed else (SPARSE,))},
    )
    has_sparse_en.cache_clear()
    if config.QDRANT_URL:  # local mode ignores payload indexes (and warns); server/cloud uses them
        c.create_payload_index(collection, "video_id", models.PayloadSchemaType.KEYWORD)
        c.create_payload_index(collection, "start", models.PayloadSchemaType.FLOAT)


@lru_cache(maxsize=16)
def has_sparse_en(collection: str) -> bool:
    return SPARSE_EN in (client().get_collection(collection).config.params.sparse_vectors or {})


def point_id(video_id: str, chunk_index: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{video_id}#{chunk_index}"))


def upsert_chunks(chunks: list[dict], dense_model: str = config.DENSE_MODEL,
                  collection: str = config.COLLECTION, text_mode: str = config.EMBED_TEXT) -> int:
    dense = embeddings.embed_passages([embed_text(c, text_mode) for c in chunks], dense_model)
    routed = has_sparse_en(collection)
    # routed collections: bm25 = mixed text, bm25_en = English only. Older single-BM25 eval
    # collections index the same text as their dense vector.
    sparse = embeddings.sparse_passages([embed_text(c, "mixed" if routed else text_mode) for c in chunks])
    sparse_en = (embeddings.sparse_passages([embed_text(c, "en") for c in chunks])
                 if routed else [None] * len(chunks))
    points = [
        models.PointStruct(
            id=point_id(c["video_id"], c["chunk_index"]),
            vector={DENSE: d, SPARSE: _sv(s)} | ({SPARSE_EN: _sv(se)} if se is not None else {}),
            payload=c,
        )
        for c, d, s, se in zip(chunks, dense, sparse, sparse_en)
    ]
    for i in range(0, len(points), 64):
        client().upsert(collection, points=points[i:i + 64])
    return len(points)


def _sv(s) -> models.SparseVector:
    return models.SparseVector(indices=s.indices.tolist(), values=s.values.tolist())


def delete_video(video_id: str) -> None:
    client().delete(config.COLLECTION, points_selector=models.FilterSelector(filter=models.Filter(
        must=[models.FieldCondition(key="video_id", match=models.MatchValue(value=video_id))])))
