"""Phase 7: answer quality. Step 1 (this file): run ask() on every golden + held-out question and
count what code can count. The LLM-judge metrics (faithfulness, relevancy, correctness) are a separate step.

Counted in code:
  timestamp validity  cited timestamps that resolve to a retrieved source / all cited (invalid ones are dropped)
  cited on target     citations that land on an expected moment (golden matching rule) / all kept citations
  not-covered rate    not-in-playlist questions answered "not covered" / all not-in-playlist questions
  false refusals      covered questions answered "not covered" / all covered questions
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
EVALS = ROOT / "evals"
OUT = EVALS / "answers"


def items() -> list[dict]:
    out = []
    for name in ("golden", "heldout"):
        for it in json.loads((EVALS / f"{name}.json").read_text(encoding="utf-8"))["items"]:
            out.append({**it, "set": name})
    return out


def generate() -> Path:
    from lecturemap.answer import ask
    from run_evals import is_relevant
    OUT.mkdir(exist_ok=True)
    rows = []
    for it in items():
        t0 = time.time()
        r = ask(it["question"], with_contexts=True)
        cites = r.get("citations", [])
        on_target = [any(is_relevant(c, m) for m in it["expected_moments"]) for c in cites]
        rows.append({
            "id": it["id"], "set": it["set"], "type": it["type"], "language": it["language"],
            "question": it["question"], "expected_answer": it.get("expected_answer", ""),
            "expected_behaviour": it.get("expected_behaviour", ""),
            "covered": bool(it["expected_moments"]), "answer": r["answer"], "not_covered": r["not_covered"],
            "mentions_only": r.get("mentions_only", False),
            "low_confidence": r.get("low_confidence"), "top_cos": r.get("top_cos"),
            "answer_language": r["language"], "contexts": r.get("contexts", []),
            "citations": [{k: c.get(k) for k in ("n", "label", "video_id", "start", "end")} for c in cites],
            "stats": r["stats"], "cited_on_target": sum(on_target), "seconds": round(time.time() - t0, 1),
        })
        print(f"{it['id']:4} {'NC ' if r['not_covered'] else ('MEN' if r.get('mentions_only') else 'ok ')} cites {r['stats'].get('valid', 0)}/"
              f"{r['stats'].get('cited', 0)} on-target {sum(on_target)} low={r.get('low_confidence')}", flush=True)
    path = OUT / f"answers_{dt.datetime.now():%Y-%m-%d_%H%M}.json"
    path.write_text(json.dumps({"model": rows and __import__("lecturemap.answer", fromlist=["x"]).ANSWER_MODEL,
                                "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def counted(rows: list[dict]) -> dict:
    def rate(num, den):
        return {"value": (num / den) if den else None, "num": num, "den": den}
    cited = sum(r["stats"].get("cited", 0) for r in rows)
    valid = sum(r["stats"].get("valid", 0) for r in rows)
    kept = sum(len(r["citations"]) for r in rows if r["covered"])
    nc = [r for r in rows if r["type"] == "not-in-playlist"]
    cov = [r for r in rows if r["covered"] and r["type"] != "partial"]
    return {
        "timestamp_validity": rate(valid, cited),
        "cited_on_target": rate(sum(r["cited_on_target"] for r in rows if r["covered"]), kept),
        "not_covered_rate": rate(sum(r["not_covered"] for r in nc), len(nc)),
        "false_refusals": rate(sum(r["not_covered"] for r in cov), len(cov)),
        "refused_ids": [r["id"] for r in rows if r["not_covered"]],
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(EVALS))
    p = generate()
    rows = json.loads(p.read_text(encoding="utf-8"))["rows"]
    print(json.dumps(counted(rows), indent=1))
    print("wrote", p.name)
