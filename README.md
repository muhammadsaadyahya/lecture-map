# LectureMap

Find where a topic is explained across a whole YouTube playlist, and play it from that second.
Built on CampusX's Hindi playlist [Generative AI using LangChain](https://www.youtube.com/playlist?list=PLKnIA16_RmvaTbihpo4MtzVm4XOQa0ER0)
(21 videos, about 22 hours). All lecture content belongs to CampusX. The app shows short excerpts only and links every moment back to YouTube.

Status: phase 3 (all 21 videos searchable; written answers with code-verified timestamps; retrieval tuned and measured on a 28-question golden set plus a 6-question held-out set, see [evals/report.md](evals/report.md)).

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
- **Index:** Qdrant (local on-disk mode), one collection with three named vectors: dense `paraphrase-multilingual-MiniLM-L12-v2` (fastembed, ONNX, no PyTorch), BM25 over English + Roman Urdu + Hindi, and BM25 over English only.
- **Search:** Qdrant Query API prefetches 30 dense and 30 BM25 candidates and fuses them with RRF. English questions use the English-only BM25; Roman Urdu questions use the mixed one. MMR (λ 0.7) then re-ranks the candidates so one video doesn't fill the list, and neighbouring hits in the same video merge into one range.
- **Not covered:** if an English question's closest chunk has a dense cosine below 0.50, search and answers say "not covered" without calling the LLM. Roman Urdu questions skip this check (MiniLM scores them lower, so a floor would hide real answers).
- **Evals:** `python evals/run_evals.py tune` compares models, chunk text, diversity strategies and the not-covered floor on `evals/golden.json`; `heldout` scores `evals/heldout.json` once with the frozen setup in `evals/final_setup.json`. Stop the API first (local Qdrant allows one process).
- **Answers:** the top 6 chunks (English, trimmed to fit Groq's 8k tokens/minute) go to `openai/gpt-oss-120b`, which must answer only from them and cite like `[Video 12 @ 27:44]`. Code parses every citation and keeps it only if that video and time fall inside a chunk that was sent; the rest are dropped and counted. No verified citation means the answer is replaced by "not covered in this playlist". Questions in Roman Urdu get Roman Urdu answers. Every Groq call is cached and logged to `data/cache/groq_usage.jsonl`.
- **Playback:** YouTube IFrame Player API, `loadVideoById({startSeconds})`. If a video can't be embedded, the app links to `watch?v=ID&t=Ns` instead.

## Tests

```bash
.venv/Scripts/python -m pytest backend/tests
```
