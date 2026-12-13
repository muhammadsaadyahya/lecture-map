"""LectureMap evals. Writes evals/results_<date>.json and evals/report.md.

Retrieval metrics are counted in code (no LLM) at k = 3 and 5, for dense only, sparse (BM25)
only and hybrid, overall and per question type, for each dense model being compared.

  python evals/run_evals.py retrieval                     # current index (e5-small)
  python evals/run_evals.py retrieval --models e5 minilm  # compare embedding models
  python evals/run_evals.py build-minilm                  # one-time: index chunks with MiniLM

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
MODES = ("dense", "sparse", "hybrid")
MODELS = {
    "e5": ("intfloat/multilingual-e5-small", config.COLLECTION),
    "minilm": ("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", config.COLLECTION + "_minilm"),
}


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


# ---------------------------------------------------------------- retrieval eval
def run_retrieval(model_keys: list[str]) -> dict:
    from lecturemap.search import retrieve
    items = [x for x in json.loads(GOLDEN.read_text(encoding="utf-8"))["items"] if x["expected_moments"]]
    out = {"n_questions": len(items), "skipped_not_in_playlist": True, "runs": {}, "per_question": {}}
    for mk in model_keys:
        model, collection = MODELS[mk]
        for mode in MODES:
            run = f"{mk}/{mode}"
            rows = []
            for it in items:
                hits = retrieve(it["question"], k=MRR_DEPTH, mode=mode, collection=collection, dense_model=model)
                row = {"id": it["id"], "type": it["type"], "language": it["language"]}
                for k in KS:
                    for name, v in score_ranking(hits, it["expected_moments"], k).items():
                        row[f"{name}@{k}"] = v
                row["mrr"] = row.pop(f"mrr@{KS[0]}")
                for k in KS[1:]:
                    row.pop(f"mrr@{k}")
                row["top5"] = [f"{h['video_id']}@{int(h['start'])}" for h in hits[:5]]
                rows.append(row)
            out["per_question"][run] = rows
            out["runs"][run] = summarise(rows)
            print(f"{run:16} " + "  ".join(f"{m}={out['runs'][run]['overall'][m]:.2f}" for m in ("hit@3", "recall@3", "precision@3", "mrr")))
    return out


def summarise(rows: list[dict]) -> dict:
    metrics = [k for k in rows[0] if "@" in k or k == "mrr"]
    groups = {"overall": rows}
    for r in rows:
        groups.setdefault(f"type:{r['type']}", []).append(r)
        groups.setdefault(f"lang:{r['language']}", []).append(r)
    return {g: {m: mean(r[m] for r in rs) for m in metrics} | {"n": len(rs)} for g, rs in groups.items()}


# ---------------------------------------------------------------- MiniLM index (comparison only)
def build_minilm() -> None:
    from lecturemap import store
    model, collection = MODELS["minilm"]
    store.ensure_collection(dense_model=model, recreate=True, collection=collection)
    n = 0
    for f in sorted(config.CHUNKS.glob("*.json")):
        n += store.upsert_chunks(json.loads(f.read_text(encoding="utf-8")), dense_model=model, collection=collection)
        print(f"  {f.stem}: total {n}")
    print(f"{collection}: {n} chunks")


# ---------------------------------------------------------------- report
def write_report(res: dict, path: Path) -> None:
    r = res["retrieval"]
    L = [f"# LectureMap eval report ({res['date']})", "",
         f"Golden set: {res['golden_items']} questions ({r['n_questions']} with expected moments are scored for retrieval; "
         "not-in-playlist questions have none and are scored in the generation evals).", "",
         "Matching: a chunk is relevant if it is from the same video and overlaps an expected moment or starts within 30 s of it.", "",
         "## Retrieval (counted in code, no LLM)", "",
         "| Run | Hit@3 | Recall@3 | Precision@3 | Hit@5 | Recall@5 | Precision@5 | MRR |", "|---|---|---|---|---|---|---|---|"]
    for run, s in r["runs"].items():
        o = s["overall"]
        L.append(f"| {run} | {o['hit@3']:.2f} | {o['recall@3']:.2f} | {o['precision@3']:.2f} | {o['hit@5']:.2f} | "
                 f"{o['recall@5']:.2f} | {o['precision@5']:.2f} | {o['mrr']:.2f} |")
    best = max(r["runs"], key=lambda k: (r["runs"][k]["overall"]["recall@5"], r["runs"][k]["overall"]["mrr"]))
    L += ["", f"### Per type and language ({best})", "", "| Group | n | Hit@3 | Recall@5 | MRR |", "|---|---|---|---|---|"]
    for g, s in r["runs"][best].items():
        if g != "overall":
            L.append(f"| {g} | {s['n']} | {s['hit@3']:.2f} | {s['recall@5']:.2f} | {s['mrr']:.2f} |")
    rows = sorted(r["per_question"][best], key=lambda x: (x["recall@5"], x["mrr"]))[:3]
    L += ["", f"### Worst 3 questions ({best})", ""]
    golden = {x["id"]: x for x in json.loads(GOLDEN.read_text(encoding="utf-8"))["items"]}
    for x in rows:
        L.append(f"- **{x['id']}** ({x['type']}) \"{golden[x['id']]['question']}\": recall@5 {x['recall@5']:.2f}, MRR {x['mrr']:.2f}. "
                 f"Cause: retrieval miss. Top 5: {', '.join(x['top5'])}")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["retrieval", "build-minilm"])
    p.add_argument("--models", nargs="+", default=["e5"], choices=list(MODELS))
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.what == "build-minilm":
        return build_minilm()
    date = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    res = {"date": date, "golden_items": len(json.loads(GOLDEN.read_text(encoding="utf-8"))["items"]),
           "config": {"window_s": config.WINDOW_S, "overlap_s": config.OVERLAP_S, "prefetch_k": config.PREFETCH_K},
           "retrieval": run_retrieval(a.models)}
    out = EVALS / f"results_{date}.json"
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    write_report(res, EVALS / "report.md")
    print(f"wrote {out.name} and report.md")


if __name__ == "__main__":
    main()
