"""LectureMap evals. Writes evals/results_<date>.json and evals/report.md.

Retrieval metrics are counted in code (no LLM) at k = 3 and 5, for dense only, sparse (BM25)
only and hybrid, overall and per question type, for each dense model being compared.

  python evals/run_evals.py build e5-en minilm-en   # one-time: build a comparison index
  python evals/run_evals.py tune                     # (a) indexes, (b) cap / MMR, (c) grouped + not-covered floor
  python evals/run_evals.py heldout                  # ONCE, final setup only, on evals/heldout.json

MATCHING (from the brief): a retrieved chunk is RELEVANT if it is from the same video and overlaps
an expected moment, or starts within 30 s of it. Each expected moment counts once when found.
Stop the API first: local Qdrant allows one process at a time.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from lecturemap import config  # noqa: E402

EVALS = ROOT / "evals"
GOLDEN = EVALS / "golden.json"
KS = (3, 5)
MRR_DEPTH = 10
NEAR_S = 30.0
HELDOUT = EVALS / "heldout.json"
MODES = ("dense", "sparse", "hybrid")
E5 = "intfloat/multilingual-e5-small"
MINILM = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# index key -> (dense model, collection, text embedded: mixed = en + roman + hindi, en = English only)
INDEXES = {
    "e5": (E5, "lecturemap", "mixed"),  # the app index until Phase 3 tuning
    "minilm": (MINILM, "lecturemap_minilm", "mixed"),
    "e5-en": (E5, "lecturemap_e5_en", "en"),
    "minilm-en": (MINILM, "lecturemap_minilm_en", "en"),
    # the app index (built by `cli ingest`): dense on mixed text, two BM25 vectors routed by question language
    "app": (MINILM, config.COLLECTION, "mixed"),
}
STRATEGIES = (["cap2", "mmr0.5", "mmr0.7"]
              + [f"group-{b}-{r:.2f}" for b in ("rrf", "dense") for r in (0.80, 0.85, 0.90)])


# ---------------------------------------------------------------- matching + metrics (pure)
def is_relevant(chunk: dict, moment: dict) -> bool:
    if chunk["video_id"] != moment["video_id"]:
        return False
    overlaps = chunk["start"] < moment["end"] and chunk["end"] > moment["start"]
    near = abs(chunk["start"] - moment["start"]) <= NEAR_S
    return overlaps or near


def score_ranking(chunks: list[dict], moments: list[dict], k: int) -> dict:
    top = chunks[:k]
    rel = [any(is_relevant(c, m) for m in moments) for c in top]
    found = {i for i, m in enumerate(moments) if any(is_relevant(c, m) for c in top)}
    first = next((i + 1 for i, c in enumerate(chunks[:MRR_DEPTH]) if any(is_relevant(c, m) for m in moments)), None)
    return {
        "precision": sum(rel) / k,
        "recall": len(found) / len(moments),
        "hit": 1.0 if any(rel) else 0.0,
        "mrr": 1.0 / first if first else 0.0,
    }


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


# ---------------------------------------------------------------- retrieval
def ranked(question: str, index: str, strategy: str) -> list[dict]:
    """One question -> ranked chunk list, for any index x strategy."""
    from lecturemap import search
    model, coll, _ = INDEXES[index]
    if strategy.startswith("final"):  # exactly what the app runs: hybrid (routed BM25) -> MMR; floor is only a flag
        camel = strategy.split("camel-")[1] if "camel-" in strategy else "off"
        return search.find(question, k=MRR_DEPTH, collection=coll, dense_model=model, camel=camel)[0]
    if strategy in MODES:
        return search.retrieve(question, k=MRR_DEPTH, mode=strategy, collection=coll, dense_model=model)
    if strategy.startswith("group-"):
        _, basis, ratio = strategy.split("-")
        return search.grouped(question, float(ratio), basis=basis, collection=coll, dense_model=model)
    hits, _ = search.candidates(question, k=config.PREFETCH_K, collection=coll, dense_model=model)
    if strategy == "cap2":
        return search.cap_per_video(hits, cap=2, top=5)[:MRR_DEPTH]
    if strategy.startswith("mmr"):
        return search.mmr(hits, lam=float(strategy[3:]), k=MRR_DEPTH)
    raise ValueError(strategy)


def score_items(items: list[dict], get_hits) -> list[dict]:
    rows = []
    for it in items:
        hits = get_hits(it)
        row = {"id": it["id"], "type": it["type"], "language": it["language"], "n_returned": len(hits),
               "n_videos": len({h["video_id"] for h in hits})}
        for k in KS:
            for name, v in score_ranking(hits, it["expected_moments"], k).items():
                row[f"{name}@{k}"] = v
        row["mrr"] = row.pop(f"mrr@{KS[0]}")
        for k in KS[1:]:
            row.pop(f"mrr@{k}")
        row["top5"] = [f"{h['video_id']}@{int(h['start'])}" for h in hits[:5]]
        rows.append(row)
    return rows


def summarise(rows: list[dict]) -> dict:
    metrics = [k for k in rows[0] if "@" in k or k in ("mrr", "n_returned", "n_videos")]
    groups = {"overall": rows}
    for r in rows:
        groups.setdefault(f"type:{r['type']}", []).append(r)
        groups.setdefault(f"lang:{r['language']}", []).append(r)
    return {g: {m: mean(r[m] for r in rs) for m in metrics} | {"n": len(rs)} for g, rs in groups.items()}


def load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["items"]


def run_tune(indexes: list[str]) -> dict:
    items = [x for x in load(GOLDEN) if x["expected_moments"]]
    out = {"n_questions": len(items), "runs": {}, "per_question": {}}
    for ix in indexes:
        for strat in MODES + tuple(STRATEGIES) + (("final", "final-camel-split", "final-camel-append") if ix == "app" else ()):
            run = f"{ix}/{strat}"
            rows = score_items(items, lambda it: ranked(it["question"], ix, strat))
            out["per_question"][run], out["runs"][run] = rows, summarise(rows)
            o, mv = out["runs"][run]["overall"], out["runs"][run]["type:multi-video"]
            print(f"{run:28} hit@3={o['hit@3']:.2f} R@5={o['recall@5']:.2f} MRR={o['mrr']:.2f} "
                  f"| multi R@5={mv['recall@5']:.2f} MRR={mv['mrr']:.2f} | avg returned {o['n_returned']:.1f}")
    return out


# ---------------------------------------------------------------- not-covered floor
def floor_analysis(index: str) -> dict:
    """Top dense cosine for every golden question; pick the floor that separates covered from not."""
    from lecturemap.lang import question_language
    from lecturemap.search import top_dense_similarity
    model, coll, _ = INDEXES[index]
    sims = [{"id": it["id"], "covered": bool(it["expected_moments"]), "lang": question_language(it["question"]),
             "top_cos": round(top_dense_similarity(it["question"], coll, model), 4)} for it in load(GOLDEN)]
    fe = config.NOT_COVERED_FLOOR_EN
    en_only = {"floor": fe,
               "covered_kept": sum(1 for x in sims if x["covered"] and (x["lang"] != "en" or x["top_cos"] >= fe)),
               "not_covered_refused": sum(1 for x in sims if not x["covered"] and x["lang"] == "en" and x["top_cos"] < fe),
               "lost": [x["id"] for x in sims if x["covered"] and x["lang"] == "en" and x["top_cos"] < fe],
               "missed": [x["id"] for x in sims if not x["covered"] and not (x["lang"] == "en" and x["top_cos"] < fe)]}
    cov = sorted(x["top_cos"] for x in sims if x["covered"])
    nc = sorted(x["top_cos"] for x in sims if not x["covered"])
    cands = sorted({x["top_cos"] for x in sims} | {0.0})

    def counts(f):
        return (sum(c >= f for c in cov), sum(c < f for c in nc))
    # most correct overall; ties -> keep more covered questions (a wrong refusal hides real content)
    best = max(cands, key=lambda f: (sum(counts(f)), counts(f)[0], -f))
    floor = best
    if counts(best) == (len(cov), len(nc)):  # separable: put the floor midway in the gap
        floor = round((max(nc) + min(cov)) / 2, 4)
    return {"index": index, "floor": floor, "covered_kept": counts(floor)[0], "covered_total": len(cov),
            "not_covered_refused": counts(floor)[1], "not_covered_total": len(nc),
            "min_covered": cov[0], "max_not_covered": nc[-1], "english_only_floor": en_only,
            "curve": {f: counts(f) for f in (0.36, 0.44, 0.46, 0.48, 0.50, 0.55)}, "per_question": sims}


# ---------------------------------------------------------------- comparison indexes
def build(index: str) -> None:
    from lecturemap import store
    model, coll, text = INDEXES[index]
    store.ensure_collection(dense_model=model, recreate=True, collection=coll, routed=(index == "app"))
    n = 0
    for f in sorted(config.CHUNKS.glob("*.json")):
        n += store.upsert_chunks(json.loads(f.read_text(encoding="utf-8")), dense_model=model,
                                 collection=coll, text_mode=text)
    print(f"{coll} ({model.split('/')[-1]}, text={text}): {n} chunks")


# ---------------------------------------------------------------- report
def _row(run, o):
    return (f"| {run} | {o['hit@3']:.2f} | {o['recall@3']:.2f} | {o['precision@3']:.2f} | {o['hit@5']:.2f} | "
            f"{o['recall@5']:.2f} | {o['precision@5']:.2f} | {o['mrr']:.2f} | {o['n_returned']:.1f} |")


HDR = ["| Run | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR | Avg returned |",
       "|---|---|---|---|---|---|---|---|---|"]


def write_report(res: dict, path: Path) -> None:
    r, fl, win = res["retrieval"], res["floor"], res["winner"]
    golden = {x["id"]: x for x in load(GOLDEN)}
    L = [f"# LectureMap eval report ({res['date']})", "",
         f"Golden set v3: {res['golden_items']} questions, all verified by the user. {r['n_questions']} have expected "
         "moments and are scored for retrieval; the 4 not-in-playlist questions are scored by the not-covered floor.", "",
         "Matching: a chunk is relevant if it is from the same video and overlaps an expected moment or starts "
         "within 30 s of it. Each expected moment counts once. Precision@k divides by k even when fewer than k "
         "results come back. MRR looks at the first 10 results.", "",
         "Avg returned: fixed-k runs always return 10 ranked chunks (metrics read the first 3 or 5); grouped runs "
         "return 2 per kept video, at most 8.", "",
         "## (a) What the vectors see: mixed (English + Roman Urdu + Hindi) vs English only", "",
         "e5 / minilm = mixed text; -en = prefix + English only (dense and BM25). app = MiniLM dense on the mixed text, "
         "plus two BM25 vectors: English-only for English questions, mixed for Roman Urdu questions "
         "(routed by the app's own language detector). MiniLM reads only the first 128 word-pieces, so 1513 of "
         "1561 MiniLM vectors are identical in mixed and English-only; for MiniLM the change is really in BM25.", "",
         *HDR]
    for run, s in r["runs"].items():
        if run.split("/")[1] in MODES:
            L.append(_row(run, s["overall"]))
    L += ["", f"## (b) and (c) Diversity strategies on hybrid ({res['strategy_index']})", "",
          "Multi-video columns are the focus (7 questions).", "",
          "| Run | Hit@3 | Recall@5 | MRR | Multi-video Recall@5 | Multi-video MRR | Avg returned | Avg videos |",
          "|---|---|---|---|---|---|---|---|"]
    for run, s in r["runs"].items():
        if run.startswith(res["strategy_index"] + "/") and run.split("/")[1] not in ("dense", "sparse"):
            o, mv = s["overall"], s["type:multi-video"]
            L.append(f"| {run} | {o['hit@3']:.2f} | {o['recall@5']:.2f} | {o['mrr']:.2f} | {mv['recall@5']:.2f} | "
                     f"{mv['mrr']:.2f} | {o['n_returned']:.1f} | {o['n_videos']:.1f} |")
    L += ["", "Cap = at most 2 chunks per video in the top 5. MMR: relevance is the RRF score scaled to 0-1, "
          "redundancy is cosine between chunk vectors. Grouped = Qdrant query_points_groups(group_by=video_id), "
          "2 chunks per video, at most 4 videos, keeping videos whose best score >= ratio x the top video's; "
          "'rrf' compares fused scores, 'dense' compares the best chunk's cosine to the query.", "",
          "## Low-confidence flag (top dense cosine, not the RRF score)", "",
          "Tested first as a hard refusal; now a soft signal: results are always returned, and `low_confidence` is set "
          "when an English question's closest chunk is under the floor. The final 'not covered' decision is made by the "
          "answer step and evaluated there (Phase 7). Counts below read 'kept' = not flagged, 'refused' = flagged.", "",
          "| Index | Floor | Covered still answered | Not-covered refused | Lowest covered | Highest not-covered |",
          "|---|---|---|---|---|---|"]
    for f in fl.values():
        L.append(f"| {f['index']} (best single floor) | {f['floor']:.4f} | {f['covered_kept']}/{f['covered_total']} | "
                 f"{f['not_covered_refused']}/{f['not_covered_total']} | {f['min_covered']:.3f} | {f['max_not_covered']:.3f} |")
    if "app" in fl:
        a, e = fl["app"], fl["app"]["english_only_floor"]
        L.append(f"| **app, English questions only (shipped as a flag)** | {e['floor']:.3f} | {e['covered_kept']}/{a['covered_total']} | "
                 f"{e['not_covered_refused']}/{a['not_covered_total']} | | |")
        L += ["", "No single floor separates them: covered questions go as low as "
              f"{a['min_covered']:.3f} and a not-covered one reaches {a['max_not_covered']:.3f}. app curve "
              "(covered kept / not-covered refused): " + ", ".join(f"{k}: {v[0]}/{v[1]}" for k, v in a["curve"].items()) + ".",
              f"Not flagged although not covered: {', '.join(e['missed']) or 'none'}; covered but flagged: {', '.join(e['lost']) or 'none'}.",
              "", "| Question | Covered | Language | Top dense cosine |", "|---|---|---|---|"]
        for x in sorted(a["per_question"], key=lambda x: x["top_cos"]):
            L.append(f"| {x['id']} | {'yes' if x['covered'] else 'no'} | {x['lang']} | {x['top_cos']:.3f} |")
    s = r["runs"][win]
    if win.startswith("app/final"):
        L += ["", "## Decisions (a change is kept only if the numbers improve)", "",
              "- (a) English-only dense vectors: not kept. For MiniLM 97% of vectors are identical anyway (128-token limit); "
              "the 3% that differ are short-English chunks where the Roman Urdu text is what Roman Urdu questions match "
              "(p12 drops from recall@5 1.00 to 0.00). For e5 it is worse on every overall metric.",
              "- (a) English-only BM25: kept, for English questions only (routed by language). Multi-video MRR 0.52 -> 0.74 "
              "with hit@3 and recall@5 unchanged; Roman Urdu questions keep the mixed BM25 (recall@5 stays 1.00).",
              "- (b) Cap of 2 per video: not kept (recall@5 0.91 -> 0.80). MMR 0.5: not kept (multi-video recall@5 0.74 -> 0.67).",
              "- (b) MMR 0.7: kept, but its effect is within noise, not an improvement: recall@5 +0.01, MRR +0.01, "
              "multi-video recall@5 +0.03, multi-video MRR -0.01, about one moment on 24 questions. It is kept because it "
              "is the only diversity step that does not cost recall.",
              "- (c) Grouped: not kept. Every ratio loses recall@5 (0.68-0.77) because it returns only 2.7-4.4 chunks; its "
              "slightly higher multi-video MRR (0.75-0.79) comes from returning fewer results, not better ones. With the RRF "
              "score the ratio is unusable: Qdrant's fused scores fall off steeply, so 0.80+ keeps about 1.4 videos.",
              "- Not-covered floor: no single value separates covered from not-covered questions, so it is shipped as a "
              "soft low_confidence flag (English questions only, 0.50), not a refusal. 'Not covered' is decided by the "
              "answer step (Phase 7).",
              "- CamelCase in questions (RecursiveCharacterTextSplitter -> recursive character text splitter): "
              + _camel_line(r)]
    L += ["", f"## Winner: {win}", "", *HDR, _row(win, s["overall"])]
    if win.startswith("app/final"):
        L += [_row("app/final (without CamelCase)", r["runs"]["app/final"]["overall"]),
              *(_row(f"app/final-camel-{m}", r["runs"][f"app/final-camel-{m}"]["overall"]) for m in ("split", "append")
                if f"app/final-camel-{m}" in r["runs"] and f"app/final-camel-{m}" != win),
              _row("e5/hybrid (app before Phase 3 tuning)", r["runs"]["e5/hybrid"]["overall"]) if "e5/hybrid" in r["runs"] else ""]
    L += ["",
          "| Type | n | Hit@3 | Recall@5 | MRR | Avg returned |", "|---|---|---|---|---|---|"]
    for g, v in s.items():
        if g != "overall":
            L.append(f"| {g} | {v['n']} | {v['hit@3']:.2f} | {v['recall@5']:.2f} | {v['mrr']:.2f} | {v['n_returned']:.1f} |")
    rows = sorted(r["per_question"][win], key=lambda x: (x["recall@5"], x["mrr"]))[:3]
    L += ["", f"### Worst 3 questions ({win})", ""]
    for x in rows:
        causes = json.loads((EVALS / "causes.json").read_text(encoding="utf-8")) if (EVALS / "causes.json").exists() else {}
        cause = causes.get(x["id"], "Cause: retrieval miss")
        L.append(f"- **{x['id']}** ({x['type']}) \"{golden[x['id']]['question']}\": recall@5 {x['recall@5']:.2f}, "
                 f"MRR {x['mrr']:.2f}. {cause}. Top 5: {', '.join(x['top5'])}")
    L += render_heldout()
    L += render_generation()
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def _camel_line(r: dict) -> str:
    if "app/final-camel-split" not in r["runs"]:
        return "not tested."
    base = r["runs"]["app/final"]["overall"]
    out = []
    for m in ("split", "append"):
        o = r["runs"][f"app/final-camel-{m}"]["overall"]
        out.append(f"{m}: hit@3 {o['hit@3']:.2f}, recall@5 {o['recall@5']:.2f}, MRR {o['mrr']:.2f}")
    return (f"tested on the golden set only (final without it: hit@3 {base['hit@3']:.2f}, recall@5 "
            f"{base['recall@5']:.2f}, MRR {base['mrr']:.2f}); " + "; ".join(out) + ". " + CAMEL_DECISION)


CAMEL_DECISION = ("Kept 'append' (keep the word, add the split form): it equals or beats every overall metric; "
                  "'split' alone lowers p5's MRR because the transcript also has the one-word form AgentExecutor.")


def pick_winner(r: dict, index: str) -> str:
    """Best diversity run on `index` by multi-video MRR, then multi-video recall@5, then overall recall@5.
    Grouped wins ties (it also gives the not-covered signal and fits the 'which video, where' UI)."""
    def key(run):
        s = r["runs"][run]
        return (round(s["type:multi-video"]["mrr"], 2), round(s["type:multi-video"]["recall@5"], 2),
                round(s["overall"]["recall@5"], 2), run.split("/")[1].startswith("group"))
    return max((k for k in r["runs"] if k.startswith(index + "/") and k.split("/")[1] not in ("dense", "sparse")), key=key)


# ---------------------------------------------------------------- held-out (run once)
def render_heldout() -> list[str]:
    """Every held-out run, oldest first (at most two: see main)."""
    files = sorted(EVALS.glob("results_heldout_*.json"))
    if not files:
        return []
    qs = {x["id"]: x["question"] for x in load(HELDOUT)}
    L = ["", f"## Held-out set ({len(qs)} questions, never used for tuning)", "",
         "Written and committed before tuning (commit 548fb2c). "
         + ("Scored twice: the first run used a wrong label for h1 (it was missing Video 2, 28:34-30:07, a real "
            "parallel-chain explanation found in the user's review). The setup was the same frozen one both times; "
            "only the label changed." if len(files) > 1 else "Scored once with the frozen final setup."), "",
         "Both runs used the setup frozen at the time: hard not-covered floor, no CamelCase handling. Since then the "
         "floor became a soft flag (no effect on the covered questions, all of which returned results) and CamelCase "
         "'append' was added after the golden-set test. The held-out set is not re-scored for those changes: a third "
         "run would turn it into a tuning set. h4 (RecursiveCharacterTextSplitter) is the question CamelCase targets.", ""]
    for f in files:
        res = json.loads(f.read_text(encoding="utf-8"))
        o = res["summary"]["overall"]
        L += [f"### Run {res['date']}: labels v{res.get('labels_version', 1)} ({res.get('reason', 'first and planned only run')})", "",
              f"Setup: {res['setup']}, not-covered floor {res['floor']:.2f} (hard refusal at the time).", "",
              "| Covered questions | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR | Avg returned |",
              "|---|---|---|---|---|---|---|---|---|",
              f"| {o['n']} | {o['hit@3']:.2f} | {o['recall@3']:.2f} | {o['precision@3']:.2f} | {o['hit@5']:.2f} | "
              f"{o['recall@5']:.2f} | {o['precision@5']:.2f} | {o['mrr']:.2f} | {o['n_returned']:.1f} |", "",
              "| Question | Type | Hit@3 | Recall@5 | MRR | Returned | Top dense cosine |", "|---|---|---|---|---|---|---|"]
        cos = {x["id"]: x for x in res["not_covered"]}
        for x in res["rows"]:
            L.append(f"| {x['id']} {qs[x['id']]} | {x['type']} | {x['hit@3']:.2f} | {x['recall@5']:.2f} | "
                     f"{x['mrr']:.2f} | {x['n_returned']} | {cos[x['id']]['top_cos']:.3f} |")
        for x in res["not_covered"]:
            if not x["covered"]:
                L.append(f"| {x['id']} {qs[x['id']]} | not-in-playlist | | | | {x['returned']} "
                         f"({'refused' if x['returned'] == 0 else 'NOT refused'}) | {x['top_cos']:.3f} |")
        L.append("")
    return L


def render_generation() -> list[str]:
    """Phase 7 section, from the latest evals/answers/judged_*.json and judge_validation_v*.json."""
    files = sorted((EVALS / "answers").glob("judged_*.json"))
    if not files:
        return []
    J = json.loads(files[-1].read_text(encoding="utf-8"))
    rows, c = J["rows"], J["counted"]
    notes = json.loads((EVALS / "answer_notes.json").read_text(encoding="utf-8")) if (EVALS / "answer_notes.json").exists() else {}

    def pct(x):
        return f"{x['value']:.0%} ({x['num']}/{x['den']})" if x["value"] is not None else "n/a"

    def avg(rs, metric):
        xs = [r[metric]["score"] for r in rs if metric in r and r[metric].get("score") is not None]
        return (f"{sum(xs) / len(xs):.2f}", len(xs)) if xs else ("n/a", 0)
    L = ["", "## Answer quality (Phase 7)", "",
         f"Answers: {J.get('answer_model')} on Groq (reasoning effort low), 6 retrieved excerpts per question, "
         "citations verified in code. "
         f"Judge: {J['judge_model']} on {J['judge_provider'].capitalize()}, temperature 0, prompt v{J['prompt_version']}, "
         "every verdict cached (re-runs are reproducible). The judge and the answering model are different models "
         "from different families.", "",
         "**Judge change.** The plan was Gemini as judge. Its free tier allows 20 requests per model per day and a "
         "full run needs about 110, so the judge moved to Qwen on Groq (separate quota, 1000 requests a day). "
         "Gemini stays selectable (JUDGE_PROVIDER=gemini).", "",
         "**Models on this Groq account.** `llama-3.3-70b-versatile` isn't available on this account (HTTP 404, "
         "model_not_found); the only general chat models are openai/gpt-oss-20b, openai/gpt-oss-120b and "
         "qwen/qwen3.8-27b. Each has a rolling 24-hour token quota, which is the real limit on long runs. "
         "Per-video summaries use gpt-oss-20b; when it hit its quota with 3 videos left (19-21), those were left to "
         "finish on the same model the next day rather than moved to gpt-oss-120b, which serves the app's answers. "
         "`reasoning_effort` is sent only to gpt-oss models, so the summary model can be swapped for one that "
         "doesn't take it.", "",
         "**Metrics: Ragas-style, own implementation** (no Ragas install). Faithfulness = share of the answer's "
         "atomic claims supported by the retrieved excerpts. Answer relevancy = mean cosine (local MiniLM) between "
         "the question and 3 questions the judge writes from the answer, multiplied by a focus check (1 / 0.5 / 0 "
         "for answers the question / a related one / not at all); the focus check is our addition, because "
         "similarity alone scored an answer to the wrong comparison (u5) at 0.82. Correctness = 0.75 x F1 of "
         "answer vs reference statements (TP / FP / FN) + 0.25 x cosine(answer, reference).", ""]
    vals = sorted((EVALS / "answers").glob("judge_validation_v*.json"))
    if vals:
        L += ["### Judge validation (10 answers labelled by the user)", "",
              "The user labelled 10 answers (good, partly wrong and not-covered cases) as supported / partly "
              "supported / unsupported, reading only the excerpts the model saw. Judge labels come from "
              "faithfulness (all claims supported / some / none) or, for 'not covered' answers, from whether the "
              "excerpts answer the question.", "", "| Judge prompt | Agreement | Disagreements |", "|---|---|---|"]
        for v in vals:
            d = json.loads(v.read_text(encoding="utf-8"))
            dis = ", ".join(f"{x['id']} (user: {x['human']}, judge: {x['judge']})" for x in d["pairs"] if x["human"] != x["judge"])
            L.append(f"| v{d['prompt_version']} | {d['agree']}/{d['n']} ({d['rate']:.0%}) | {dis or 'none'} |")
        L += ["", "Split by check: faithfulness agrees on 6/7 answered questions in every version; the refusal check "
              "(u6, u7, h6) agrees on 2/3 in every version, but on a different item each time.", "",
              "- v1 -> v2: faithfulness counts paraphrases and direct consequences as supported (only added facts or "
              "contradictions are unsupported); the refusal check gained 'partly' for excerpts that mention the topic "
              "in passing (fixes u6); relevancy gained the focus check (u5: 0.82 -> 0.41).",
              "- v2 -> v3: 'partly' narrowed to mentions of the specific thing asked, because v2 also counted a "
              "related term (a SQL chain, for h6). That fixed h6 and flipped u6 back.",
              "- Stopped there: further rewording would only fit these 3 labels. The refusal check is unreliable at "
              "the 'passing mention' boundary, so it feeds no reported score: not-covered and partial results below "
              "come from code (did the system say 'not covered'?) plus the behaviour check.",
              "- h5 stays a disagreement: the judge flags claims the excerpts don't state (the decorator exposes a "
              "description; the LLM calls invoke; the LLM invokes tools 'automatically' though Video 17 says binding is "
              "needed). That is stricter than the user's reading, not a prompt bug.",
              "- The judge flagged the same claims the user did on p5 (the executor sends the query to the agent, not "
              "the tools), u4 ('change behavior more fundamentally') and p12 (general Pydantic knowledge filling a "
              "retrieval gap).",
              "- Caveat: all three versions are measured on the same 10 answers that motivated the changes.", ""]
    L += ["### Counted in code (no judge)", "", "| Metric | Value |", "|---|---|",
          f"| Timestamp validity (cited timestamps that resolve to a retrieved excerpt) | {pct(c['timestamp_validity'])} |",
          f"| Citations on an expected moment (covered questions) | {pct(c['cited_on_target'])} |",
          f"| Not-covered rate (not-in-playlist questions answered 'not covered') | {pct(c['not_covered_rate'])} |",
          f"| False refusals (covered questions answered 'not covered', partial excluded) | {pct(c['false_refusals'])} |", "",
          "### Not-covered and partial questions (scored on behaviour, not faithfulness)", "",
          "| Question | Type | Expected | Result | Low-confidence flag |", "|---|---|---|---|---|"]
    for r in rows:
        if "behaviour" in r:
            exp = "say not covered" if r["type"] == "not-in-playlist" else "point to the passing mentions"
            b = r["behaviour"]
            L.append(f"| {r['id']} {r['question']} | {r['type']} | {exp} | {'pass' if b['pass'] else 'FAIL'}: {b['reason']} | "
                     f"{'yes' if r.get('low_confidence') else 'no'} |")
    L += ["", "**u6 fix (passing mentions).** A first attempt changed the main answer prompt to point to passing "
          "mentions; it also turned u4 and p12 (covered) into mention-only replies and made h6 (not covered) cite a "
          "'SQL databases' chain as a mention of a text-to-SQL agent. The shipped fix keeps the answer prompt "
          "unchanged and adds a separate step that runs only after the model says NOT_COVERED: it proposes the "
          "question's subject and the excerpts that name it, and code keeps a mention only if that excerpt literally "
          "contains the subject phrase; the reply ('The playlist doesn't explain this, but it's mentioned at ...') is "
          "written by code. Re-run on all 34 questions: u6 passes, the 5 not-covered questions are still refused, "
          "and no covered question is refused."]
    ans = [r for r in rows if "faithfulness" in r and r["type"] not in ("not-in-playlist", "partial")]
    L += ["", f"### Judge metrics ({len(ans)} answered covered questions)", "",
          "| Group | n | Faithfulness | Answer relevancy | Correctness |", "|---|---|---|---|---|"]
    groups = [("all", ans), ("golden", [r for r in ans if r["set"] == "golden"]), ("held-out", [r for r in ans if r["set"] == "heldout"])]
    for t in ("fact", "explanation", "tricky-wording", "multi-video"):
        groups.append((f"type: {t}", [r for r in ans if r["type"] == t]))
    for lg in ("en", "ur"):
        groups.append((f"language: {'English' if lg == 'en' else 'Roman Urdu'}", [r for r in ans if r["language"] == lg]))
    for name, rs in groups:
        if rs:
            L.append(f"| {name} | {len(rs)} | {avg(rs, 'faithfulness')[0]} | {avg(rs, 'relevancy')[0]} | {avg(rs, 'correctness')[0]} |")
    full = sum(1 for r in ans if r["faithfulness"]["score"] >= 0.999)
    L += ["", f"Fully faithful answers (every claim supported): {full}/{len(ans)}.", "", "### Weakest answers", ""]
    worst = sorted(ans, key=lambda r: (r["faithfulness"]["score"], r["correctness"]["score"]))[:3]
    worst += [r for r in sorted(ans, key=lambda r: r["relevancy"]["score"])[:3] if r not in worst][:1]
    for r in worst:
        bad = [x["claim"] for x in r["faithfulness"]["claims"] if not x["supported"]]
        L.append(f"- **{r['id']}** \"{r['question']}\": faithfulness {r['faithfulness']['score']:.2f}, relevancy "
                 f"{r['relevancy']['score']:.2f}, correctness {r['correctness']['score']:.2f}. "
                 + (notes.get(r["id"]) or (f"Unsupported: {bad[0]}" if bad else "")))
    L += ["", "### Known retrieval issues (left as is, not tuned further)", "",
          "- **p12** (TypedDict vs Pydantic, Roman Urdu): retrieval misses the 1:02:58 moment where the teacher says "
          "when to use which, so the answer falls back on general Pydantic knowledge (faithfulness drops).",
          "- **u5** (structured output vs output parser, Roman Urdu): 'structured output' retrieves StructuredOutputParser "
          "material instead of with_structured_output, so the answer compares the wrong pair (relevancy drops).",
          "Both are Roman Urdu questions, the known weak spot. Fixing them means retrieval changes, which would need a "
          "new round of golden-set tuning and a fresh held-out set."]
    return L


def run_heldout(index: str, strategy: str, floor: float) -> dict:
    from lecturemap.search import top_dense_similarity
    model, coll, _ = INDEXES[index]
    items = load(HELDOUT)
    nc = []
    def hits(it):
        top = top_dense_similarity(it["question"], coll, model)
        got = [] if top < floor else ranked(it["question"], index, strategy)
        nc.append({"id": it["id"], "covered": bool(it["expected_moments"]), "top_cos": round(top, 4), "returned": len(got)})
        return got
    covered = [x for x in items if x["expected_moments"]]
    rows = score_items(covered, hits)
    for it in items:
        if not it["expected_moments"]:
            hits(it)
    return {"setup": f"{index}/{strategy}", "floor": floor, "rows": rows, "summary": summarise(rows), "not_covered": nc}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["build", "tune", "report", "heldout"])
    p.add_argument("indexes", nargs="*")
    p.add_argument("--strategy-index", default=None)
    p.add_argument("--rescore-reason", default=None, help="held-out only: why it is being scored a second time")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.what == "build":
        for ix in a.indexes:
            build(ix)
        return
    if a.what == "report":  # rewrite report.md from the latest tuning results (e.g. after editing causes.json)
        latest = max(EVALS.glob("results_20*.json"))
        write_report(json.loads(latest.read_text(encoding="utf-8")), EVALS / "report.md")
        return print(f"report.md rewritten from {latest.name}")
    date = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    if a.what == "heldout":
        final = json.loads((EVALS / "final_setup.json").read_text(encoding="utf-8"))
        done = sorted(EVALS.glob("results_heldout_*.json"))
        if len(done) >= 2 or (done and not a.rescore_reason):
            sys.exit(f"held-out already scored {len(done)}x; a second run needs --rescore-reason, a third is not allowed")
        res = run_heldout(final["index"], final["strategy"], final["floor"]) | {
            "date": date, "labels_version": json.loads(HELDOUT.read_text(encoding="utf-8"))["version"],
            "reason": a.rescore_reason or "first and planned only run"}
        (EVALS / f"results_heldout_{date}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
        print("\n".join(render_heldout()))
        return print("now run: python evals/run_evals.py report")
    idx = a.indexes or list(INDEXES)
    r = run_tune(idx)
    floors = {ix: floor_analysis(ix) for ix in idx}
    best_ix = a.strategy_index or max(idx, key=lambda ix: (r["runs"][f"{ix}/hybrid"]["overall"]["recall@5"],
                                                         r["runs"][f"{ix}/hybrid"]["overall"]["mrr"]))
    if "app" in idx:  # decided from the (a)/(b)/(c) tables; see report
        best_ix, win = "app", ("app/final-camel-append" if config.QUERY_CAMEL == "append" else "app/final")
    else:
        win = pick_winner(r, best_ix)
    res = {"date": date, "golden_items": len(load(GOLDEN)),
           "config": {"window_s": config.WINDOW_S, "overlap_s": config.OVERLAP_S, "prefetch_k": config.PREFETCH_K},
           "retrieval": r, "floor": floors, "strategy_index": best_ix, "winner": win}
    out = EVALS / f"results_{date}.json"
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    write_report(res, EVALS / "report.md")
    for f in floors.values():
        print(f"floor {f['index']}: {f['floor']:.3f} covered {f['covered_kept']}/{f['covered_total']} "
              f"not-covered refused {f['not_covered_refused']}/{f['not_covered_total']} "
              f"(min covered {f['min_covered']:.3f}, max not-covered {f['max_not_covered']:.3f})")
    print(f"strategy index {best_ix}; winner {win}; wrote {out.name} and report.md")


if __name__ == "__main__":
    main()
