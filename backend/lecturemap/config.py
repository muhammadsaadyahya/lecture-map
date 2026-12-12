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
COLLECTION = os.getenv("QDRANT_COLLECTION", "lecturemap")
DENSE_MODEL = os.getenv("DENSE_MODEL", "intfloat/multilingual-e5-small")
SPARSE_MODEL = "Qdrant/bm25"
PREFETCH_K = 30
MERGE_GAP_S = 15.0  # hits in the same video closer than this become one range

QDRANT_URL = os.getenv("QDRANT_URL") or None
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None
GROQ_API_KEY = os.getenv("GROQ_API_KEY") or None

for d in (META_DIR, CAPTIONS_RAW, TRANSCRIPTS, CHUNKS):
    d.mkdir(parents=True, exist_ok=True)
