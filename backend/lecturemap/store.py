"""Qdrant: one collection, named dense + sparse vectors, payload indexes on video_id/start."""
from __future__ import annotations

import atexit
import uuid
from functools import lru_cache

from qdrant_client import QdrantClient, models

from . import config, embeddings
from .chunking import embed_text

DENSE = "dense"
SPARSE = "bm25"


@lru_cache(maxsize=1)
def client() -> QdrantClient:
    if config.QDRANT_URL:
        c = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY)
    else:
        c = QdrantClient(path=str(config.QDRANT_PATH))
    atexit.register(c.close)
    return c


def ensure_collection(dense_model: str = config.DENSE_MODEL, recreate: bool = False,
                      collection: str = config.COLLECTION) -> None:
    c = client()
    if c.collection_exists(collection):
        if not recreate:
            return
        c.delete_collection(collection)
    c.create_collection(
        collection,
        vectors_config={DENSE: models.VectorParams(
            size=embeddings.DENSE_DIMS[dense_model], distance=models.Distance.COSINE)},
        sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    if config.QDRANT_URL:  # local mode ignores payload indexes (and warns); server/cloud uses them
        c.create_payload_index(collection, "video_id", models.PayloadSchemaType.KEYWORD)
        c.create_payload_index(collection, "start", models.PayloadSchemaType.FLOAT)


def point_id(video_id: str, chunk_index: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{video_id}#{chunk_index}"))


def upsert_chunks(chunks: list[dict], dense_model: str = config.DENSE_MODEL,
                  collection: str = config.COLLECTION) -> int:
    texts = [embed_text(c) for c in chunks]
    dense = embeddings.embed_passages(texts, dense_model)
    sparse = embeddings.sparse_passages(texts)
    points = [
        models.PointStruct(
            id=point_id(c["video_id"], c["chunk_index"]),
            vector={
                DENSE: d,
                SPARSE: models.SparseVector(indices=s.indices.tolist(), values=s.values.tolist()),
            },
            payload=c,
        )
        for c, d, s in zip(chunks, dense, sparse)
    ]
    for i in range(0, len(points), 64):
        client().upsert(collection, points=points[i:i + 64])
    return len(points)


def delete_video(video_id: str) -> None:
    client().delete(config.COLLECTION, points_selector=models.FilterSelector(filter=models.Filter(
        must=[models.FieldCondition(key="video_id", match=models.MatchValue(value=video_id))])))
