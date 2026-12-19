# LectureMap

Find where a topic is explained across a whole YouTube playlist, and play it from that second.

Built on the Hindi/Urdu playlist [Generative AI using LangChain](https://www.youtube.com/playlist?list=PLKnIA16_RmvaTbihpo4MtzVm4XOQa0ER0) by [CampusX](https://www.youtube.com/@campusx-official) (21 videos, about 22 hours), for English and Urdu readers.

- **Ask** in English or Roman Urdu. You get the moments where it's taught, and a short answer written only from those moments, with every timestamp checked in code.
- **Topic map:** one lane per video showing where a topic is explained and where it's only mentioned. Click any mark to play from there.
- **Turn it into a lesson:** 4–6 clips from across the course, ordered from basics to advanced, played back to back with title cards.
- **Summaries** per video, per topic, or for the next 10 minutes of what you're watching. Every point links to its moment.

## 🎥 Project Demo

A narrated 1.5-minute walkthrough: asking a question, playing the cited moment, the topic map, lessons, summaries, moments, Roman Urdu, the video filter and the evaluation results.

https://github.com/user-attachments/assets/c1caeadd-8935-485d-b153-a90dc75ec43a

![Searching "retrievers": the player, a cited answer beside it, and the map of where it's taught below](docs/screenshots/answer_and_map.png)

| A 4-clip lesson, played back to back | Topic summary, every point cited |
|---|---|
| ![A lesson on retrievers with title cards over the player](docs/screenshots/lesson.png) | ![Topic summary of retrievers, each sentence linked to its moment](docs/screenshots/topic_summary.png) |

| Home: the course, chapter by chapter | On a phone | On a phone: a lesson |
|---|---|---|
| ![The home page with the search and every video's chapters](docs/screenshots/home.png) | ![The home page on mobile](docs/screenshots/mobile_home.png) | ![A lesson on mobile](docs/screenshots/mobile_lesson.png) |

## Credits and content

All lectures, teaching and video belong to **CampusX** ([YouTube channel](https://www.youtube.com/@campusx-official)). LectureMap is an independent study tool and is not affiliated with CampusX. It streams the videos through YouTube's official embedded player, shows only short excerpts (about one minute of transcript at a time), and links every moment back to YouTube. Full transcripts are never displayed or exported.

**What's in this repo:** code, evaluation sets (questions, timestamps, reference answers) and evaluation results. **What isn't:** captions, transcripts, chunks, summaries, the search index and the LLM cache. All of that lives under `data/`, which is git-ignored and rebuilt locally by the ingest CLI. API keys go in `.env` (also git-ignored; see `.env.example`).

## Run it

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Windows path; use .venv/bin on macOS/Linux
cp .env.example .env                                         # add GROQ_API_KEY (needed for translation and answers)

# ingest (local CLI only; caches everything under data/)
cd backend
../.venv/Scripts/python -m lecturemap.cli ingest --videos 14 15 16
../.venv/Scripts/python -m lecturemap.cli search "what is a vector store"
../.venv/Scripts/python -m lecturemap.cli summarize --all     # per-video summaries, cached; re-run to resume after a daily limit

# API
cd ..
.venv/Scripts/python -m uvicorn lecturemap.api:app --app-dir backend --port 8000

# frontend
cd frontend && npm install && npm run dev                    # http://localhost:5173
```

## Results

Full tables, per-question results and the reasoning behind each choice: [evals/report.md](evals/report.md).

### Retrieval (Phase 3)

Measured on 24 hand-checked questions with known moments (`evals/golden.json`). A result counts if it's in the right video and overlaps the expected moment or starts within 30 s of it.

| | Hit@3 | Recall@5 | Precision@5 | MRR | Multi-video Recall@5 | Multi-video MRR |
|---|---|---|---|---|---|---|
| Before (e5-small, hybrid) | 0.83 | 0.82 | 0.62 | 0.76 | 0.57 | 0.66 |
| After (MiniLM, routed BM25, MMR, CamelCase) | 0.96 | 0.92 | 0.57 | 0.86 | 0.77 | 0.73 |

Precision@5 fell slightly (0.62 → 0.57), mostly from the switch to MiniLM: it finds more of the expected moments (recall@5 0.82 → 0.91) but also ranks some nearby, less relevant chunks in the top 5. MMR then trades near-duplicate results for coverage across videos. Most questions have only 1–2 correct moments, which caps precision@5 well below 1.

- **Held-out check.** 6 questions were written before tuning and never used to tune (5 of them have expected moments). The same setup scored hit@3 0.80, recall@5 0.70 and MRR 0.70 on them, against 0.96 / 0.92 / 0.86 on the golden set. That gap is partial overfitting: the choices were made on a small set of 24 questions, so the golden-set numbers are optimistic. One held-out question failed completely: a CamelCase class name written in Roman Urdu. The CamelCase fix added afterwards targets it, but has not been scored on the held-out set.
- **Grouped retrieval lost.** Qdrant's group-by (best chunks per video) returned only 2.7–4.4 results instead of 10, so recall@5 dropped to 0.68–0.77.
- **MMR's gain is within noise** on a set this small. It was kept because it stops one video filling the list.

### Answer quality (Phase 7)

Written answers to the 28 covered questions (golden + held-out) were scored with Ragas-style metrics in our own implementation: faithfulness, answer relevancy and correctness. The judge is `qwen/qwen3.8-27b`, a different model family from the answering model (`openai/gpt-oss-120b`). It runs at temperature 0, and every verdict is cached.

- **Faithfulness 0.94:** 24 of 28 answers are fully faithful (every claim backed by the excerpts the model saw).
- **The judge was checked against hand labels:** it agreed on 8 of 10 answers labelled by hand.
- **5 of 5 not-covered questions were refused** ("This isn't covered in this playlist"), and **no covered question was refused**.
- **When a topic is only mentioned in passing,** the answer says so and links to those moments instead of explaining it.
- **Every cited timestamp is checked in code:** 64 of 64 pointed into an excerpt the model was given.
- **Roman Urdu is the weak spot:** faithfulness 0.86, relevancy 0.64 and correctness 0.62, against 0.94 / 0.71 / 0.68 overall.
- **Known retrieval misses** (left as is, listed in the report): p12, where the moment that answers it isn't retrieved, and u5, which gets a faithful answer to a neighbouring question.

### Lessons and summaries (Phase 7)

Same judge (Qwen), which is a different model family from the lesson builder (gpt-oss-120b) and the summariser (gpt-oss-20b). Scores count yes = 1, partly = 0.5 and no = 0. Details: [evals/features.md](evals/features.md).

- **Lesson builder, 10 topics:**
  - Every lesson has 4–6 clips, with no overlapping clips.
  - Clips judged on topic: 0.91.
  - Order judged basics to advanced in 7 of 10 lessons, with the other 3 "partly". That's a known issue, noted per lesson.
  - The code verifier replaced 11 of the 44 clip times the model proposed with a safe window inside the right span.
- **Per-video summaries, all 21 videos:**
  - 0.78 of points supported by the transcript at their timestamp (107 of 160 fully, 37 partly, 16 not).
  - All timestamps are valid.
  - 14 of 21 videos score 0.75 or more; the weakest is Video 4 (Prompts, 0.43), where several points describe what the lecturer builds a few minutes later than the cited time.
- **Topic summaries, 3 topics:** 0.89 supported (0.92 / 0.75 / 1.00), up from 0.55 when the model wrote them freely.
  - Each sentence now restates one cited moment (a verified video-summary point or a transcript excerpt).
  - Code drops any sentence whose citation isn't a real source, or whose words aren't found at that moment.
  - Remaining miss: "output parsers" lists the four parsers at a moment where the judge's 160-word window only shows the definition.

## How it works

```mermaid
flowchart TB
    subgraph OFF["Once, from the command line"]
        YT["YouTube captions"] --> TR["Roman Urdu +<br/>English translation"]
        TR --> CH["Chunks of about 60 s"]
        TR --> SUM["Video summaries<br/>saved as files"]
    end
    subgraph ON["Each question"]
        UI["React app +<br/>YouTube player"] <--> API["FastAPI"]
        API --> SE["Hybrid search<br/>meaning + keywords"]
        SE --> LLM["Groq LLM<br/>answer or lesson"]
        LLM --> CK["Code checks every<br/>timestamp"]
        CK --> API
    end
    CH --> QD[("Qdrant")]
    QD --> SE
    SUM --> API
```

- **Captions:** YouTube's Hindi auto-captions (Devanagari), fetched once with yt-dlp (captions only, never video). The audience reads English and Urdu, so the app never shows Devanagari: each line is romanized to Roman Urdu (rule-based, `romanize.py`) and translated to English.
  YouTube's English auto-translation is rate-limited (HTTP 429), so English lines come from Groq in cached batches (`cli translate`).
- **Chunks:** about 60 s windows with 10 s overlap that never cross a YouTube chapter. Each chunk is prefixed with "video title › chapter".
- **Index:** Qdrant (local on-disk mode), one collection with three named vectors: dense `paraphrase-multilingual-MiniLM-L12-v2` (fastembed, ONNX, no PyTorch), BM25 over English + Roman Urdu + Hindi, and BM25 over English only.
- **Search:** Qdrant Query API prefetches 30 dense and 30 BM25 candidates and fuses them with RRF. English questions use the English-only BM25; Roman Urdu questions use the mixed one. CamelCase words in a question also get their spelled-out form (`RecursiveCharacterTextSplitter` → `recursive character text splitter`), because that's how the teacher says them. MMR (λ 0.7) then re-ranks the candidates so one video doesn't fill the list, and neighbouring hits in the same video merge into one range.
- **Topic map:** one ruled line per video. Every chunk is scored against the topic (dense cosine rescaled per topic, blended 75/25 with BM25); strong neighbouring chunks merge into spans. A span of 2.5+ minutes, or a strong hit in a chapter named after the topic, is drawn as *explained here*; shorter ones as *mentioned in passing*. Click either to play from there.
- **Weak matches:** if an English question's closest chunk has a dense cosine below 0.50, results still come back but are marked `low_confidence`, and the page says they're weak matches. Whether the playlist covers a question is decided by the answer step, which says "not covered in this playlist" when the retrieved excerpts don't answer it. Roman Urdu questions are never flagged (MiniLM scores them lower across the board).
- **Evals:** `python evals/run_evals.py tune` compares models, chunk text, diversity strategies and the not-covered floor on `evals/golden.json`; `heldout` scores `evals/heldout.json` once with the frozen setup in `evals/final_setup.json`. Stop the API first (local Qdrant allows one process).
- **Answers:** the top 6 chunks (English, trimmed to fit Groq's 8k tokens/minute) go to `openai/gpt-oss-120b`, which must answer only from them and cite like `[Video 12 @ 27:44]`. Code parses every citation and keeps it only if that video and time fall inside a chunk that was sent; the rest are dropped and counted. No verified citation means the answer is replaced by "not covered in this playlist". Questions in Roman Urdu get Roman Urdu answers. Every Groq call is cached and logged to `data/cache/groq_usage.jsonl`.
- **Lesson:** from the topic map's spans (explained-here first, up to 10), one Groq call picks 4–6 clips, orders them from basics to advanced and writes a title card and one line per clip. Code checks every clip: it must sit inside its span (±3 s) and last 40 s–8 min, otherwise it's replaced by a safe window around the span's strongest minute; overlapping clips are dropped and the lesson is topped up to 4. The player shows each title card, plays the clip to its end time, then moves on, with a segmented progress bar.
- **Summaries:** each video is summarised once, offline (`cli summarize`), map-reduce style on `openai/gpt-oss-20b` (a separate quota from answers): one call per ~10-minute part lists its key points with the time of the transcript line each came from, then one call picks the 6–8 most useful. Code keeps a point only if its time falls inside that part and its key words appear in the transcript there; the final points must reuse a verified point's time. Topic summaries restate cited moments only: the model may use the verified video-summary points inside each topic-map span and the span's transcript excerpt, one source per sentence, and code drops any sentence whose source id is invalid or fewer than half of whose content words appear at that moment. "Summarise 10 minutes from here" makes one call over that stretch of transcript; longer ranges reuse the cached per-video points.
- **Playback:** YouTube IFrame Player API, `loadVideoById({startSeconds})`. If a video can't be embedded, the app links to `watch?v=ID&t=Ns` instead.

## Tests

```bash
.venv/Scripts/python -m pytest backend/tests
```
