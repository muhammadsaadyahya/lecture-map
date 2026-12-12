"""Dense (multilingual) + sparse (BM25) encoders via fastembed (ONNX, no PyTorch).

Two dense candidates, compared on the golden set in phase 3:
  - intfloat/multilingual-e5-small   384-d, 512 tokens, needs "query:"/"passage:" prefixes
  - sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2   384-d, 128 tokens
"""
from __future__ import annotations

from functools import lru_cache

from fastembed import SparseTextEmbedding, TextEmbedding

from . import config

E5 = "intfloat/multilingual-e5-small"
MINILM = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

DENSE_DIMS = {E5: 384, MINILM: 384}


def _register_custom() -> None:
    """e5-small is not in fastembed's built-in list; register its ONNX export."""
    from fastembed.common.model_description import ModelSource, PoolingType

    known = {m["model"] for m in TextEmbedding.list_supported_models()}
    if E5 not in known:
        TextEmbedding.add_custom_model(
            model=E5,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf=E5),
            dim=384,
            model_file="onnx/model.onnx",
        )


@lru_cache(maxsize=4)
def dense_model(name: str = config.DENSE_MODEL) -> TextEmbedding:
    if name == E5:
        _register_custom()
    return TextEmbedding(model_name=name, cache_dir=str(config.DATA / "models"))


@lru_cache(maxsize=1)
def sparse_model() -> SparseTextEmbedding:
    return SparseTextEmbedding(model_name=config.SPARSE_MODEL, cache_dir=str(config.DATA / "models"))


def embed_passages(texts: list[str], name: str = config.DENSE_MODEL) -> list[list[float]]:
    if name == E5:
        texts = [f"passage: {t}" for t in texts]
    return [v.tolist() for v in dense_model(name).embed(texts, batch_size=16)]


def embed_query(text: str, name: str = config.DENSE_MODEL) -> list[float]:
    if name == E5:
        text = f"query: {text}"
    return next(iter(dense_model(name).embed([text]))).tolist()


def sparse_passages(texts: list[str]):
    return list(sparse_model().embed(texts, batch_size=32))


def sparse_query(text: str):
    return next(iter(sparse_model().query_embed(text)))
