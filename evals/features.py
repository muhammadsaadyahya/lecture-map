"""Phase 7 feature evals: the lesson builder (10 topics) and summaries (all 21 videos + 3 topics).

Lessons and topic summaries are fetched from the running API (it holds the local Qdrant lock);
per-video summaries are read from data/summaries/ (built offline by `cli summarize`).

Counted in code:
  lessons    clips (4-6 expected), clips the verifier had to fix or drop, overlapping clips, total minutes
  summaries  timestamps inside the video, chapters touched by at least one point
Judged (qwen/qwen3.8-27b, temperature 0, cached; lessons are written by gpt-oss-120b and summaries by
gpt-oss-20b, so the judge is a different model family from both):
  lessons    is each clip about the topic (yes / partly / no), judged on the transcript at the clip;
             does the order go from basics to advanced (yes / partly / no)
  summaries  is each point supported by the transcript at its timestamp (yes / partly / no)

  python evals/features.py run        # writes evals/features_<date>.json and evals/features.md after each item
  python evals/features.py run --wait # same, but waits for the summary model's quota instead of marking topics pending
  python evals/features.py report     # rewrites evals/features.md from the latest json
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from lecturemap import config  # noqa: E402  (loads .env)
from lecturemap.answer import clock, label  # noqa: E402
from lecturemap.groq_client import chat  # noqa: E402
from lecturemap.summaries import _chunks, load_summary  # noqa: E402
from lecturemap.youtube import playlist_meta  # noqa: E402

EVALS = ROOT / "evals"
API = "http://127.0.0.1:8000"
JUDGE_MODEL = "qwen/qwen3.8-27b"
PROMPT_VERSION = 1
NOTES = EVALS / "feature_notes.json"   # hand-written notes on known issues, shown in features.md

LESSON_TOPICS = ["retrievers", "text splitters", "output parsers", "how RAG works", "vector stores",
                 "prompt templates", "runnables", "tool calling", "structured output", "chat history"]
SUMMARY_VIDEOS = list(range(1, 22))  # all 21 (playlist order: Intro 1, Intro 2, Video 1 ... Video 18, Bonus)
TOPIC_SUMMARIES = ["retrievers", "output parsers", "tool calling"]
WINDOW_WORDS = 160
SCORE = {"yes": 1.0, "partly": 0.5, "no": 0.0}


def verdict(v) -> str:
    """The judge sometimes answers 'y' / 'Yes' / 'partially': read the first letter."""
    return {"y": "yes", "p": "partly", "n": "no"}.get(str(v or "").strip().lower()[:1], "")

LESSON_JUDGE = """You check a short video lesson built from clips of a lecture course (CampusX, "Generative AI using LangChain"; transcripts are English translations of Hindi/Urdu).

TOPIC: {topic}

CLIPS, in the order the lesson plays them. For each: its title card, the one-line reason it was picked, and the start of what is actually said in the clip.
{clips}

Return JSON only:
{{"clips": [{{"n": 1, "on_topic": "yes|partly|no", "reason": "few words"}}],
  "order": "yes|partly|no", "order_reason": "one sentence"}}
- on_topic: "yes" if the transcript shows this clip teaches the TOPIC, "partly" if it is related or only touches it, "no" if it is about something else.
- order: "yes" if the clips go from basics (what it is, why) to more advanced (how, code, variations), "partly" if mostly, "no" if clearly not."""

POINTS_JUDGE = """You check a summary of lecture videos (CampusX, "Generative AI using LangChain"; transcripts are English translations of Hindi/Urdu). Each summary point comes with the transcript at the time it links to.

{points}

For each point, is it supported by its transcript? "yes" if the transcript says it (paraphrase is fine), "partly" if part of it is there but something is added or overstated, "no" if the transcript doesn't say it.

Return JSON only: {{"points": [{{"n": 1, "supported": "yes|partly|no", "reason": "few words"}}]}}"""


def _wait_s(msg: str) -> float:
    """'try again in 6m54.3s' -> seconds (Groq's daily token quota is a rolling window)."""
    import re
    m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", msg)
    if not m:
        return 600.0
    h, mi, s = (float(x) if x else 0.0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def judge(prompt: str) -> dict:
    import time
    from lecturemap.groq_client import GroqUnavailable
    for _ in range(12):
        try:
            return json.loads(chat([{"role": "user", "content": prompt}], model=JUDGE_MODEL, temperature=0,
                                   json_mode=True, max_tokens=3000, purpose=f"features-v{PROMPT_VERSION}"))
        except GroqUnavailable as e:
            if "daily limit" not in str(e):
                raise
            wait = _wait_s(str(e)) + 20
            print(f"  judge quota: waiting {wait / 60:.1f} min", flush=True)
            time.sleep(wait)
    raise RuntimeError("judge quota did not recover")


def window(video_id: str, start: float, end: float | None = None, words: int = WINDOW_WORDS) -> str:
    """English transcript from `start` (the chunk containing it) onwards, cut to `words`."""
    cs = [c for c in _chunks(video_id) if c["end"] > start and (end is None or c["start"] < end)]
    w = " ".join(c["text"] for c in cs).split()
    return " ".join(w[:words]) + (" …" if len(w) > words else "")


def post(path: str, body: dict, tries: int = 8) -> dict:
    import time
    for attempt in range(tries):
        r = requests.post(API + path, json=body, timeout=600)
        if r.status_code == 429:  # free-tier limit on the generating model: wait and retry
            if attempt == tries - 1:
                break
            print(f"  {path}: busy, waiting 5 min", flush=True)
            time.sleep(300)
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"{path} still rate-limited")


# ---------------------------------------------------------------- lessons
def eval_lesson(topic: str) -> dict:
    les = post("/lesson", {"topic": topic})
    clips = les["clips"]
    st = les.get("stats", {})
    overlaps = sum(1 for i, a in enumerate(clips) for b in clips[i + 1:]
                   if a["video_id"] == b["video_id"] and a["start"] < b["end"] and b["start"] < a["end"])
    row = {"topic": topic, "title": les["title"], "n_clips": len(clips), "total_min": round(les.get("total_s", 0) / 60, 1),
           "proposed": st.get("proposed"), "kept_as_proposed": st.get("kept"), "fixed": st.get("fixed", 0),
           "dropped": st.get("dropped", 0), "topped_up": st.get("topped_up", 0), "overlaps": overlaps,
           "low_confidence": les.get("low_confidence"), "model": les.get("model"),
           "clips": [{k: c[k] for k in ("n", "label", "start", "end", "card", "why", "kind")} for c in clips]}
    if not clips:
        return row
    listing = "\n\n".join(f"{c['n']}. {c['card']} ({c['label']}, {clock(c['start'])}-{clock(c['end'])})\n"
                          f"Why: {c['why'] or '-'}\nTranscript: {window(c['video_id'], c['start'], c['end'])}" for c in clips)
    v = judge(LESSON_JUDGE.format(topic=topic, clips=listing))
    row["judge"] = v
    on = [SCORE.get(verdict(x.get("on_topic")), 0.0) for x in v.get("clips", [])]
    row["on_topic"] = round(sum(on) / len(on), 3) if on else None
    row["order"] = verdict(v.get("order"))
    return row


# ---------------------------------------------------------------- summaries
def judge_points(points: list[dict]) -> tuple[float | None, list]:
    listing = "\n\n".join(f"{i}. POINT: {p['text']}\n   TRANSCRIPT at {p['clock']}: {p['window']}" for i, p in enumerate(points, 1))
    v = judge(POINTS_JUDGE.format(points=listing))
    sc = [SCORE.get(verdict(x.get("supported")), 0.0) for x in v.get("points", [])]
    return (round(sum(sc) / len(sc), 3) if sc else None), v.get("points", [])


def eval_video_summary(video_no: int) -> dict:
    meta = next(v for v in playlist_meta() if v["video_no"] == video_no)
    s = load_summary(meta["video_id"])
    if not s:
        return {"video": label(video_no), "missing": True}
    pts = [{**p, "window": window(meta["video_id"], p["t"])} for p in s["points"]]
    valid = sum(1 for p in pts if 0 <= p["t"] < meta["duration"])
    chapters = meta.get("chapters") or []
    touched = sum(1 for c in chapters if any(c["start"] <= p["t"] < c["end"] for p in s["points"]))
    score, verdicts = judge_points(pts)
    return {"video": label(video_no), "title": meta["title"].split("|")[0].strip(), "n_points": len(pts),
            "timestamps_valid": f"{valid}/{len(pts)}", "chapters_touched": f"{touched}/{len(chapters)}",
            "supported": score, "verdicts": verdicts, "map_dropped": len(s["stats"]["map_dropped"]),
            "map_kept": s["stats"]["map_kept"], "model": s["model"]}


def eval_topic_summary(topic: str, tries: int = 1) -> dict:
    """tries=1: if the summary model is out of quota, mark it pending instead of waiting (it's cached once made)."""
    try:
        r = post("/summary/topic", {"topic": topic}, tries=tries)
    except (RuntimeError, requests.RequestException) as e:
        return {"topic": topic, "pending": True, "reason": str(e)[:160]}
    if r.get("not_covered"):
        return {"topic": topic, "not_covered": True}
    cites = {c["n"]: c for c in r["citations"]}
    pts = [{"text": q["text"], "clock": f"{cites[q['n']]['label']} {clock(cites[q['n']]['start'])}",
            "window": window(cites[q["n"]]["video_id"], cites[q["n"]]["start"])} for q in r.get("points") or []]
    score, verdicts = judge_points(pts)
    st = r.get("stats", {})
    return {"topic": topic, "method": r.get("method"), "n_points": len(pts), "proposed": st.get("proposed"),
            "dropped": len(st.get("dropped") or []), "dropped_items": st.get("dropped") or [],
            "supported": score, "verdicts": verdicts, "points": [p["text"] for p in pts]}


# ---------------------------------------------------------------- report
def render(d: dict) -> str:
    les, vs, ts = d["lessons"], d["video_summaries"], d["topic_summaries"]
    L = ["# Feature evals (Phase 7)", "",
         f"Run {d['run']}. Judge: {JUDGE_MODEL} on Groq, temperature 0, every verdict cached. Lessons are built by "
         "openai/gpt-oss-120b and summaries by openai/gpt-oss-20b, so the judge is a different model family from both. "
         "Scores: yes = 1, partly = 0.5, no = 0.", "",
         "## Lesson builder (10 topics)", "",
         "| Topic | Clips | Minutes | Fixed by verifier | Overlaps | On topic | Order basics to advanced |",
         "|---|---|---|---|---|---|---|"]
    for r in les:
        L.append(f"| {r['topic']} | {r['n_clips']} | {r['total_min']} | {r['fixed']} fixed, {r['dropped']} dropped, "
                 f"{r['topped_up']} added | {r['overlaps']} | {r.get('on_topic')} | {r.get('order')} |")
    ok = [r for r in les if r["n_clips"]]
    on = [r["on_topic"] for r in ok if r.get("on_topic") is not None]
    L += ["", f"- Lessons with 4-6 clips: {sum(4 <= r['n_clips'] <= 6 for r in les)}/{len(les)}; overlapping clips: "
          f"{sum(r['overlaps'] for r in les)}.",
          f"- Clips on topic (judge, mean): {sum(on) / len(on):.2f}." if on else "- No clips judged.",
          f"- Order judged basics to advanced: {sum(r.get('order') == 'yes' for r in ok)}/{len(ok)} yes, "
          f"{sum(r.get('order') == 'partly' for r in ok)} partly, {sum(r.get('order') == 'no' for r in ok)} no.",
          f"- Clip times proposed by the model that the verifier had to replace: {sum(r['fixed'] for r in les)} of "
          f"{sum(r['proposed'] or 0 for r in les)}.", ""]
    weak = [(r, c) for r in les for c in (r.get("judge", {}).get("clips") or []) if verdict(c.get("on_topic")) != "yes"]
    if weak:
        L += ["Clips not fully on topic:", ""]
        for r, c in weak:
            clip = next((x for x in r["clips"] if x["n"] == c.get("n")), None)
            if clip:
                L.append(f"- {r['topic']}, clip {clip['n']} \"{clip['card']}\" ({clip['label']} {clock(clip['start'])}): "
                         f"{c.get('on_topic')}, {c.get('reason', '')}")
        L.append("")
    off_order = [r for r in ok if r.get("order") != "yes"]
    notes = json.loads(NOTES.read_text(encoding="utf-8")).get("order", {}) if NOTES.exists() else {}
    if off_order:
        L += ["**Known issue: lesson order** (noted, not fixed yet). Where the judge said the order is only partly "
              "basics to advanced:", ""]
        L += [f"- **{r['topic']}:** {notes.get(r['topic']) or r['judge'].get('order_reason', '')}" for r in off_order]
        L.append("")
    L += [f"## Per-video summaries ({len(vs)} videos)", "",
          "| Video | Points | Timestamps valid | Chapters touched | Supported by transcript |", "|---|---|---|---|---|"]
    for r in vs:
        if r.get("missing"):
            L.append(f"| {r['video']} | not built yet | | | |")
        else:
            L.append(f"| {r['video']} {r['title']} | {r['n_points']} | {r['timestamps_valid']} | {r['chapters_touched']} | {r['supported']} |")
    notes = json.loads(NOTES.read_text(encoding="utf-8")) if NOTES.exists() else {}
    done_v = [r["supported"] for r in vs if r.get("supported") is not None]
    if done_v:
        L += ["", f"Mean supported: {sum(done_v) / len(done_v):.2f} over {len(done_v)} videos."]
    if notes.get("video_summaries"):
        L += ["", notes["video_summaries"]]
    before = notes.get("topic_before", {})
    L += ["", "## Topic summaries (3 topics)", "",
          "Built only by restating cited moments: the verified per-video summary points inside each topic-map span, "
          "plus the span's transcript excerpt. Each sentence cites one moment. Code drops a sentence whose citation "
          "isn't one of the sources, or when fewer than half of its content words are found at the cited moment.", "",
          "| Topic | Sentences kept | Dropped by code | Supported by transcript | Before (free-written) |",
          "|---|---|---|---|---|"]
    for r in ts:
        b = before.get(r["topic"], "")
        if r.get("pending"):
            L.append(f"| {r['topic']} | pending: the summary model (gpt-oss-20b) was out of its daily quota | | | {b} |")
        elif r.get("not_covered"):
            L.append(f"| {r['topic']} | not covered | | | {b} |")
        else:
            L.append(f"| {r['topic']} | {r['n_points']} | {r['dropped']} of {r['proposed']} | {r['supported']} | {b} |")
    done = [r["supported"] for r in ts if r.get("supported") is not None]
    if done and before:
        mb = sum(before.values()) / len(before)
        L += ["", f"Mean supported: {sum(done) / len(done):.2f} now, {mb:.2f} before."]
    if notes.get("topic_summaries"):
        L += ["", notes["topic_summaries"]]
    weakp = [(r[key], p) for rows, key in ((vs, "video"), (ts, "topic")) for r in rows
             for p in (r.get("verdicts") or []) if verdict(p.get("supported")) != "yes"]
    if weakp:
        L += ["", "Points not fully supported:", ""]
        L += [f"- {src}, point {p.get('n')}: {p.get('supported')}, {p.get('reason', '')}" for src, p in weakp]
    return "\n".join(L) + "\n"


def run(topic_tries: int = 1) -> Path:
    """Saves the json and features.md after every item, so a stop (quota, crash) keeps what's done.
    Re-running is cheap: every lesson, summary and verdict is cached."""
    d = {"run": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "judge_model": JUDGE_MODEL, "prompt_version": PROMPT_VERSION,
         "lessons": [], "video_summaries": [], "topic_summaries": []}
    out = EVALS / f"features_{dt.datetime.now():%Y-%m-%d_%H%M}.json"

    def save():
        out.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
        (EVALS / "features.md").write_text(render(d), encoding="utf-8")

    for t in LESSON_TOPICS:
        d["lessons"].append(eval_lesson(t))
        r = d["lessons"][-1]
        print(f"lesson {t}: {r['n_clips']} clips, on topic {r.get('on_topic')}, order {r.get('order')}", flush=True)
        save()
    for n in SUMMARY_VIDEOS:
        d["video_summaries"].append(eval_video_summary(n))
        print("video", n, d["video_summaries"][-1].get("supported"), flush=True)
        save()
    for t in TOPIC_SUMMARIES:
        d["topic_summaries"].append(eval_topic_summary(t, tries=topic_tries))
        r = d["topic_summaries"][-1]
        print("topic", t, "pending" if r.get("pending") else r.get("supported"), flush=True)
        save()
    print("wrote", out.name, "and features.md")
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "report":
        latest = max(EVALS.glob("features_*.json"))
        (EVALS / "features.md").write_text(render(json.loads(latest.read_text(encoding="utf-8"))), encoding="utf-8")
        print("features.md rewritten from", latest.name)
    else:  # run [--wait]: --wait retries topic summaries for up to ~40 min instead of marking them pending
        run(topic_tries=8 if "--wait" in sys.argv else 1)
