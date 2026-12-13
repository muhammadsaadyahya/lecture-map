"""Central settings. Keys come only from the environment / .env (never logged)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

PLAYLIST_ID = "PLKnIA16_RmvaTbihpo4MtzVm4XOQa0ER0"
PLAYLIST_URL = f"https://www.youtube.com/playlist?list={PLAYLIST_ID}"
CHANNEL_NAME = "CampusX"
CHANNEL_URL = "https://www.youtube.com/@campusx-official"

DATA = ROOT / "data"
META_DIR = DATA / "meta"
CAPTIONS_RAW = DATA / "captions_raw"
TRANSCRIPTS = DATA / "transcripts"
CHUNKS = DATA / "chunks"
QDRANT_PATH = DATA / "qdrant"

# Chunking
WINDOW_S = 60.0
OVERLAP_S = 10.0
MIN_TAIL_S = 20.0  # a leftover shorter than this is folded into the previous window

# Retrieval
COLLECTION = os.getenv("QDRANT_COLLECTION", "lecturemap_v2")  # "lecturemap" = the older e5 index, kept for evals
# Chosen in Phase 3 on golden v3 (see evals/report.md): MiniLM, dense on the mixed text,
# BM25 routed by question language, MMR re-ranking, English-only not-covered floor.
DENSE_MODEL = os.getenv("DENSE_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
EMBED_TEXT = os.getenv("EMBED_TEXT", "mixed")  # dense text: "mixed" (en + roman + hindi) or "en" (prefix + English)
MMR_LAMBDA = 0.7          # relevance vs diversity when re-ranking the 30 hybrid candidates
NOT_COVERED_FLOOR_EN = 0.50  # top dense cosine below this -> low_confidence flag (English questions only; a hint, not a refusal)
QUERY_CAMEL = os.getenv("QUERY_CAMEL", "append")  # split CamelCase words in questions: "off", "split" or "append"
SPARSE_MODEL = "Qdrant/bm25"
PREFETCH_K = 30
MERGE_GAP_S = 15.0  # hits in the same video closer than this become one range

QDRANT_URL = os.getenv("QDRANT_URL") or None
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None
GROQ_API_KEY = os.getenv("GROQ_API_KEY") or None

for d in (META_DIR, CAPTIONS_RAW, TRANSCRIPTS, CHUNKS):
    d.mkdir(parents=True, exist_ok=True)
