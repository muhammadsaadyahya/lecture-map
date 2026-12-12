# LectureMap

Find where a topic is explained across a whole YouTube playlist, and play it from that second.
Built on CampusX's Hindi playlist [Generative AI using LangChain](https://www.youtube.com/playlist?list=PLKnIA16_RmvaTbihpo4MtzVm4XOQa0ER0)
(21 videos, about 22 hours). All lecture content belongs to CampusX. The app shows short excerpts only and links every moment back to YouTube.

Status: phase 1 (3 videos ingested, hybrid search, playback at the moment).

## Run it

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Windows path; use .venv/bin on macOS/Linux
cp .env.example .env                                         # add GROQ_API_KEY (needed for translation and answers)

# ingest (local CLI only; caches everything under data/)
cd backend
../.venv/Scripts/python -m lecturemap.cli ingest --videos 14 15 16
../.venv/Scripts/python -m lecturemap.cli search "what is a vector store"

# API
cd ..
.venv/Scripts/python -m uvicorn lecturemap.api:app --app-dir backend --port 8000

# frontend
cd frontend && npm install && npm run dev                    # http://localhost:5173
```

## How it works (so far)

- **Captions:** YouTube's Hindi auto-captions (Devanagari), fetched once with yt-dlp (captions only, never video). The audience reads English and Urdu, so the app never shows Devanagari: each line is romanized to Roman Urdu (rule-based, `romanize.py`) and translated to English.
  YouTube's English auto-translation is rate-limited (HTTP 429), so English lines come from Groq in cached batches (`cli translate`).
- **Chunks:** about 60 s windows with 10 s overlap that never cross a YouTube chapter. Each chunk is prefixed with "video title › chapter".
- **Index:** Qdrant (local on-disk mode) with one collection holding two named vectors: dense `intfloat/multilingual-e5-small` (fastembed, ONNX, no PyTorch) and sparse BM25 (`Qdrant/bm25`).
- **Search:** Qdrant Query API prefetches dense and BM25 candidates and fuses them with RRF. Neighbouring hits in the same video merge into one range.
- **Playback:** YouTube IFrame Player API, `loadVideoById({startSeconds})`. If a video can't be embedded, the app links to `watch?v=ID&t=Ns` instead.

## Tests

```bash
.venv/Scripts/python -m pytest backend/tests
```
