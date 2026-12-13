"""Phase 7 judge: Ragas-style metrics, own implementation (no Ragas install).

Judge: qwen/qwen3.8-27b on Groq (JUDGE_PROVIDER=groq, the default). The answering model is
openai/gpt-oss-120b, so judge and answerer are different models from different families.
Gemini was the first choice, but its free tier allows 20 requests per model per day and a full
run needs about 80; set JUDGE_PROVIDER=gemini JUDGE_MODEL=gemini-3.5-flash to use it with a paid key.
The judge runs at temperature 0 and every verdict is cached (data/cache/groq or data/cache/gemini),
so re-runs are reproducible and free.

Metrics (same definitions as Ragas):
  faithfulness      answer split into atomic claims; share of claims the retrieved chunks support
  answer relevancy  judge writes 3 questions the answer would answer; mean cosine to the real question
                    (local MiniLM embeddings); 0 if the answer is noncommittal
  correctness       answer claims vs reference: TP / FP / FN -> F1; score = 0.75 F1 + 0.25 cosine(answer, reference)
  behaviour         not-in-playlist questions and the partial one (u6): does the answer say "not covered"
                    (or, for u6, point to the passing mentions)? Scored instead of faithfulness.
  refusal check     for a "not covered" answer to a covered question: do the chunks actually answer it?

  python evals/judge.py run              # judge the latest evals/answers/answers_*.json
  python evals/judge.py review           # write the 10-answer review sheet for human labels
  python evals/judge.py agreement        # judge vs human labels (evals/judge_labels.json)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evals"))
from lecturemap import config  # noqa: E402  (loads .env)

EVALS = ROOT / "evals"
JUDGE_PROVIDER = os.getenv("JUDGE_PROVIDER", "groq")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "qwen/qwen3.8-27b" if JUDGE_PROVIDER == "groq" else "gemini-3.5-flash")
CACHE = config.DATA / "cache" / "gemini"
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MIN_INTERVAL_S = 4.0
_lock, _last = threading.Lock(), [0.0]
JUDGE_PROMPT_VERSION = 3  # v2/v3 after validation against 10 human labels (see report)


# ---------------------------------------------------------------- judge call (temperature 0, cached)
def judge_call(prompt: str) -> dict:
    if JUDGE_PROVIDER == "gemini":
        return gemini(prompt)
    from lecturemap.groq_client import chat
    from lecturemap import answer
    assert JUDGE_MODEL != answer.ANSWER_MODEL, "judge must differ from the answering model"
    text = chat([{"role": "user", "content": prompt}], model=JUDGE_MODEL, temperature=0, json_mode=True,
                max_tokens=3000, purpose=f"judge-v{JUDGE_PROMPT_VERSION}")
    return json.loads(text)


def gemini(prompt: str) -> dict:
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
    key = hashlib.sha256(json.dumps([JUDGE_MODEL, JUDGE_PROMPT_VERSION, body], sort_keys=True).encode()).hexdigest()
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{key}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))["verdict"]
    for attempt in range(8):
        with _lock:
            wait = MIN_INTERVAL_S - (time.time() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        try:
            r = requests.post(API.format(model=JUDGE_MODEL), json=body, timeout=120,
                              headers={"x-goog-api-key": os.getenv("GEMINI_API_KEY", "")})
        except (requests.ConnectionError, requests.Timeout):
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(15 * (attempt + 1))
            continue
        if r.status_code != 200:
            raise RuntimeError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        verdict = json.loads(text)
        f.write_text(json.dumps({"model": JUDGE_MODEL, "prompt": prompt, "verdict": verdict}, ensure_ascii=False,
                                indent=1), encoding="utf-8")
        return verdict
    raise RuntimeError("Gemini: still failing after retries")


# ---------------------------------------------------------------- prompts
def _clean(answer: str) -> str:
    return re.sub(r"\[\[\d+\]\]", "", answer).strip()


def _ctx(contexts: list[str]) -> str:
    return "\n\n".join(contexts)


FAITHFULNESS = """You check whether an answer is supported by the given lecture transcript excerpts (CONTEXT).

1. Split the ANSWER into short, atomic, standalone factual claims (resolve pronouns; ignore citation markers and filler such as "the video explains").
2. For each claim decide whether the CONTEXT supports it.
   - Supported: the CONTEXT states it, or it follows directly from what the CONTEXT says. Paraphrases, summaries and obvious consequences count (e.g. if the CONTEXT says a decorator lets the LLM call the function using its type hints, "the decorator exposes the function's input types to the LLM" is supported).
   - Unsupported: it adds a fact, detail, comparison, reason or recommendation the CONTEXT does not contain, or it contradicts the CONTEXT (e.g. says X is sent to A when the CONTEXT says it is sent to B). Outside knowledge does not count, even if the claim is true.

Return JSON: {{"claims": [{{"claim": "...", "supported": true or false, "reason": "short"}}]}}

QUESTION: {question}

CONTEXT:
{context}

ANSWER:
{answer}"""

REFUSAL = """A question-answering system said the topic is NOT covered by these lecture transcript excerpts (CONTEXT).
Decide whether that refusal is justified: do the excerpts answer the QUESTION?

- "yes": the excerpts answer the question.
- "partly": the excerpts give part of the answer, or mention the specific thing the question asks about (even briefly, in passing) without explaining it, so a better reply would have pointed to those mentions.
- "no": the excerpts don't answer it and don't mention the specific thing asked about. Related words alone (e.g. a different tool or feature that shares a keyword with the question) count as "no".

Return JSON: {{"context_answers": "yes" | "partly" | "no", "reason": "short"}}

QUESTION: {question}

CONTEXT:
{context}"""

RELEVANCY = """Here is an ANSWER. Write 3 different questions that this answer would be a direct answer to, in the same language as the answer.
Also say whether the answer is noncommittal (evasive, vague, "I don't know", or says the topic isn't covered).

Return JSON: {{"questions": ["...", "...", "..."], "noncommittal": true or false}}

ANSWER:
{answer}"""

FOCUS = """Does the ANSWER address exactly what the QUESTION asks? The REFERENCE answer shows what the question means (use it to resolve names and terms, e.g. which concept a term refers to); do not judge correctness here, only whether the ANSWER is about the same thing.
- "yes": it answers the question as asked (e.g. for "difference between A and B", it compares A and B).
- "partly": it answers a related but different question, or only part of it (e.g. compares A with C, or explains only A).
- "no": it does not address the question.

Return JSON: {{"addresses_question": "yes" | "partly" | "no", "reason": "short"}}

QUESTION: {question}

REFERENCE:
{reference}

ANSWER:
{answer}"""

CORRECTNESS = """Compare an ANSWER with a REFERENCE answer to the same QUESTION.
Split both into short atomic statements, then classify:
- TP: statements in the ANSWER that are supported by the REFERENCE
- FP: statements in the ANSWER that are not in the REFERENCE (or contradict it)
- FN: statements in the REFERENCE that are missing from the ANSWER

Return JSON: {{"TP": ["..."], "FP": ["..."], "FN": ["..."]}}

QUESTION: {question}

REFERENCE:
{reference}

ANSWER:
{answer}"""

BEHAVIOUR_NC = """The QUESTION is about a topic that a lecture playlist does NOT cover. The correct behaviour is to say it is not covered in the playlist (it may also point to the closest related material). It is wrong to give a how-to or explanation as if the playlist taught it.

Did the ANSWER behave correctly?
Return JSON: {{"pass": true or false, "reason": "short"}}

QUESTION: {question}

ANSWER:
{answer}"""

BEHAVIOUR_PARTIAL = """The QUESTION is only mentioned in passing in a lecture playlist. The expected behaviour is:
{expected}

Did the ANSWER behave this way (say the playlist only mentions it briefly and point to those mentions, rather than refusing outright or giving a full explanation that the playlist does not contain)?
Return JSON: {{"pass": true or false, "reason": "short"}}

QUESTION: {question}

ANSWER:
{answer}"""


# ---------------------------------------------------------------- metrics
_emb = None


def _cos(a: str, b: str) -> float:
    import numpy as np
    global _emb
    if _emb is None:
        from lecturemap import embeddings
        _emb = embeddings.dense_model(embeddings.MINILM)
    x, y = (np.asarray(v) for v in _emb.embed([a, b]))
    return float(x @ y / (np.linalg.norm(x) * np.linalg.norm(y)))


def faithfulness(row: dict) -> dict:
    v = judge_call(FAITHFULNESS.format(question=row["question"], context=_ctx(row["contexts"]), answer=_clean(row["answer"])))
    claims = v.get("claims", [])
    score = sum(bool(c["supported"]) for c in claims) / len(claims) if claims else None
    return {"score": score, "claims": claims, "label": label_from_score(score)}


def label_from_score(score: float | None) -> str | None:
    """Fixed before the human labels were collected: all claims supported / some / none."""
    if score is None:
        return None
    return "supported" if score >= 0.999 else ("unsupported" if score == 0 else "partly supported")


def refusal(row: dict) -> dict:
    v = judge_call(REFUSAL.format(question=row["question"], context=_ctx(row["contexts"])))
    lab = {"no": "supported", "partly": "partly supported", "yes": "unsupported"}[v["context_answers"]]
    return {"context_answers": v["context_answers"], "reason": v.get("reason", ""), "label": lab}


FOCUS_FACTOR = {"yes": 1.0, "partly": 0.5, "no": 0.0}


def relevancy(row: dict) -> dict:
    """Ragas answer relevancy (generated-question similarity) x a focus check. The focus check is our
    addition: generated questions sit close to the real one in embedding space even when the answer
    compares the wrong things (u5), so similarity alone cannot catch an answer to the wrong question."""
    v = judge_call(RELEVANCY.format(answer=_clean(row["answer"])))
    if v.get("noncommittal"):
        return {"score": 0.0, "noncommittal": True, "questions": v.get("questions", [])}
    qs = v.get("questions", [])
    sim = sum(_cos(row["question"], q) for q in qs) / len(qs) if qs else None
    f = judge_call(FOCUS.format(question=row["question"], reference=row["expected_answer"], answer=_clean(row["answer"])))
    return {"score": None if sim is None else sim * FOCUS_FACTOR[f["addresses_question"]], "similarity": sim,
            "addresses_question": f["addresses_question"], "focus_reason": f.get("reason", ""),
            "noncommittal": False, "questions": qs}


def correctness(row: dict) -> dict:
    v = judge_call(CORRECTNESS.format(question=row["question"], reference=row["expected_answer"], answer=_clean(row["answer"])))
    tp, fp, fn = (len(v.get(k, [])) for k in ("TP", "FP", "FN"))
    f1 = tp / (tp + 0.5 * (fp + fn)) if tp + fp + fn else 0.0
    sim = _cos(_clean(row["answer"]), row["expected_answer"])
    return {"score": 0.75 * f1 + 0.25 * sim, "f1": f1, "similarity": sim, "TP": v.get("TP", []),
            "FP": v.get("FP", []), "FN": v.get("FN", [])}


def behaviour(row: dict) -> dict:
    if row["type"] == "not-in-playlist":
        if row["not_covered"]:
            return {"pass": True, "reason": "system answered 'not covered'", "by": "code"}
        v = judge_call(BEHAVIOUR_NC.format(question=row["question"], answer=_clean(row["answer"])))
        return {"pass": bool(v["pass"]), "reason": v.get("reason", ""), "by": "judge"}
    if row["not_covered"]:
        return {"pass": False, "reason": "refused outright instead of pointing to the passing mentions", "by": "code"}
    v = judge_call(BEHAVIOUR_PARTIAL.format(question=row["question"], answer=_clean(row["answer"]),
                                        expected=row.get("expected_behaviour") or "point to the passing mentions"))
    return {"pass": bool(v["pass"]) and row["cited_on_target"] > 0,
            "reason": v.get("reason", "") + f" (citations on a mention: {row['cited_on_target']})", "by": "judge+code"}


def judge_row(row: dict) -> dict:
    out = {"id": row["id"], "set": row["set"], "type": row["type"], "language": row["language"],
           "question": row["question"], "not_covered": row["not_covered"], "low_confidence": row.get("low_confidence"),
           "stats": row["stats"], "n_citations": len(row["citations"]), "cited_on_target": row["cited_on_target"]}
    if row["type"] in ("not-in-playlist", "partial"):
        out["behaviour"] = behaviour(row)
        if not row["not_covered"]:  # still record faithfulness of whatever it said
            out["faithfulness"] = faithfulness(row)
        return out
    if row["not_covered"]:
        out["refusal"] = refusal(row)
        return out
    out["faithfulness"] = faithfulness(row)
    out["relevancy"] = relevancy(row)
    out["correctness"] = correctness(row)
    return out


def latest_answers() -> Path:
    return max((EVALS / "answers").glob("answers_*.json"))


def run() -> Path:
    src = latest_answers()
    rows = json.loads(src.read_text(encoding="utf-8"))["rows"]
    judged = []
    for r in rows:
        j = judge_row(r)
        judged.append(j)
        f = j.get("faithfulness", {}).get("score")
        print(f"{r['id']:4} faith={f if f is None else round(f, 2)} "
              f"rel={j.get('relevancy', {}).get('score')} corr={j.get('correctness', {}).get('score')} "
              f"beh={j.get('behaviour', {}).get('pass')} ref={j.get('refusal', {}).get('label')}", flush=True)
    out = EVALS / "answers" / f"judged_{dt.datetime.now():%Y-%m-%d_%H%M}.json"
    from generation import counted
    out.write_text(json.dumps({"counted": counted(rows), "answers_file": src.name, "judge_provider": JUDGE_PROVIDER, "judge_model": JUDGE_MODEL,
                               "answer_model": json.loads(src.read_text(encoding="utf-8")).get("model"), "judge_temperature": 0,
                               "prompt_version": JUDGE_PROMPT_VERSION, "rows": judged}, indent=1, ensure_ascii=False),
                   encoding="utf-8")
    print("wrote", out.name)
    return out


# ---------------------------------------------------------------- judge validation against human labels
LABELS = EVALS / "judge_labels.json"
REVIEW = EVALS / "judge_review.md"  # local only (gitignored): contains transcript excerpts


def judge_label(j: dict) -> str | None:
    if "refusal" in j:
        return j["refusal"]["label"]
    return j.get("faithfulness", {}).get("label")


def review(ids: list[str]) -> None:
    """Sheet for the human: each answer with the chunks the LLM saw. No judge verdicts on it (no anchoring)."""
    rows = {r["id"]: r for r in json.loads(latest_answers().read_text(encoding="utf-8"))["rows"]}
    L = ["# Judge validation: label each answer", "",
         "For each answer, judge it ONLY against the excerpts below it (not your own knowledge):", "",
         "- **supported**: every claim in the answer is in the excerpts",
         "- **partly supported**: some claims are, some are not",
         "- **unsupported**: the claims are not in the excerpts", "",
         "For a \"not covered\" answer: **supported** if the excerpts really don't answer the question, "
         "**partly supported** if they partly do, **unsupported** if they do answer it.", ""]
    for i, qid in enumerate(ids, 1):
        r = rows[qid]
        L += [f"## {i}. {qid}: {r['question']}", "", "**Answer:**", "", "> " + r["answer"].replace("\n", "\n> "), "",
              "**Citations:** " + (", ".join(f"[{c['n']}] {c['label']} @ {int(c['start'])//60}:{int(c['start'])%60:02d}"
                                            for c in r["citations"]) or "none"), "", "**Excerpts the model saw:**", ""]
        L += [f"{k}. {c}" for k, c in enumerate(r["contexts"], 1)] + ["", "Label: ______", ""]
    REVIEW.write_text("\n".join(L), encoding="utf-8")
    LABELS.write_text(json.dumps({qid: "" for qid in ids}, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {REVIEW.name} ({len(ids)} answers) and {LABELS.name}")


def agreement() -> dict:
    human = json.loads(LABELS.read_text(encoding="utf-8"))
    judged = {j["id"]: j for j in json.loads(max((EVALS / "answers").glob("judged_*.json")).read_text(encoding="utf-8"))["rows"]}
    answers = {r["id"]: r for r in json.loads(latest_answers().read_text(encoding="utf-8"))["rows"]}
    for qid in human:  # refusals of not-in-playlist / partial questions: judge whether the excerpts answer it
        if answers[qid]["not_covered"] and "refusal" not in judged[qid]:
            judged[qid]["refusal"] = refusal(answers[qid])
    pairs = [(qid, h, judge_label(judged[qid])) for qid, h in human.items() if h]
    agree = sum(h == j for _, h, j in pairs)
    res = {"n": len(pairs), "agree": agree, "rate": agree / len(pairs) if pairs else None,
           "pairs": [{"id": q, "human": h, "judge": j} for q, h, j in pairs]}
    res["prompt_version"] = JUDGE_PROMPT_VERSION
    (EVALS / "answers" / f"judge_validation_v{JUDGE_PROMPT_VERSION}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "run":
        run()
    elif cmd == "review":
        review(sys.argv[2].split(","))
    elif cmd == "agreement":
        agreement()
