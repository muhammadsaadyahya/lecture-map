import pytest
"""Fast tests for the pure logic (no models, no network). Run: python -m pytest backend/tests"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lecturemap import chunking  # noqa: E402
from lecturemap.search import merge_hits  # noqa: E402


def _lines(n, step=3.0):
    return [{"start": i * step, "duration": step, "text": f"w{i}", "en": None} for i in range(n)]


def test_windows_overlap_and_tail():
    w = chunking._windows(0, 175)
    assert w[0] == (0, 60)
    assert w[1][0] == 50  # 10 s overlap
    assert w[-1][1] == 175  # short tail folded in, nothing past the end


def test_chunks_never_cross_chapters():
    video = {"video_id": "v", "video_no": 1, "title": "T | x", "duration": 300,
             "chapters": [{"title": "A", "start": 0, "end": 95}, {"title": "B", "start": 95, "end": 300}]}
    cs = chunking.chunk_video(video, {"lines": _lines(100)})
    for c in cs:
        ch = next(x for x in video["chapters"] if x["title"] == c["chapter"])
        assert ch["start"] <= c["start"] and c["end"] <= ch["end"]
    assert cs[0]["prefix"] == "T › A"
    assert [c["chunk_index"] for c in cs] == list(range(len(cs)))


def test_no_chapters_uses_whole_video():
    video = {"video_id": "v", "video_no": 1, "title": "T", "duration": 120, "chapters": []}
    cs = chunking.chunk_video(video, {"lines": _lines(40)})
    assert cs and all(c["chapter"] == "" for c in cs)


def _hit(vid, start, end, rank, score=0.5):
    return {"video_id": vid, "video_no": 1, "title": "T", "chapter": "c",
            "start": start, "end": end, "rank": rank, "score": score, "chunk_index": rank}


def test_merge_neighbours_same_video():
    hits = [_hit("a", 100, 160, 1), _hit("a", 150, 210, 3), _hit("b", 0, 60, 2), _hit("a", 900, 960, 4)]
    ms = merge_hits(hits)
    assert [(m["video_id"], m["start"], m["end"]) for m in ms] == [("a", 100, 210), ("b", 0, 60), ("a", 900, 960)]


def test_merge_keeps_best_rank():
    ms = merge_hits([_hit("a", 100, 160, 5), _hit("a", 165, 220, 2)])
    assert len(ms) == 1 and ms[0]["rank"] == 2


def test_align_english_same_and_different_timing():
    from lecturemap.transcripts import _align_english
    lines = [{"start": 0.0, "text": "a"}, {"start": 3.0, "text": "b"}, {"start": 6.0, "text": "c"}]
    _align_english(lines, [{"start": 0.0, "text": "A"}, {"start": 3.0, "text": "B"}, {"start": 6.0, "text": "C"}])
    assert [l["en"] for l in lines] == ["A", "B", "C"]
    lines = [{"start": 0.0, "text": "a"}, {"start": 3.0, "text": "b"}, {"start": 6.0, "text": "c"}]
    _align_english(lines, [{"start": 0.1, "text": "A1"}, {"start": 1.5, "text": "A2"}, {"start": 6.2, "text": "C"}])
    assert [l["en"] for l in lines] == ["A1 A2", None, "C"]


def test_glossary_fixes_terms():
    from lecturemap.glossary import fix_terms
    s = fix_terms("In Lang Chan we use ulama, a pedantic model, Rag and hugging face json with Lama Index")
    assert s == "In LangChain we use Ollama, a Pydantic model, RAG and Hugging Face JSON with LlamaIndex"
    assert fix_terms("storage and dragging") == "storage and dragging"


def _src(no, start, end, idx=0):
    from lecturemap.answer import label
    return {"label": label(no), "video_id": f"v{no}", "video_no": no, "title": "T", "chapter": "c",
            "start": start, "end": end, "chunk_index": idx}


def test_verify_keeps_valid_and_drops_invented():
    from lecturemap.answer import verify_citations
    srcs = [_src(14, 1647.0, 1707.0), _src(15, 172.0, 231.0, 1)]   # Video 12 @ 27:27-28:27, Video 13 @ 2:52-3:51
    text = ("A vector store keeps embeddings [Video 12 @ 27:44]. A retriever fetches chunks [Video 13 @ 3:00]. "
            "Made up [Video 9 @ 14:00]. Wrong time [Video 12 @ 40:00]. Two at once [Video 12 @ 27:30, Video 13 @ 2:52].")
    out, cites, st = verify_citations(text, srcs)
    assert st["cited"] == 6 and st["valid"] == 4 and st["dropped"] == 2
    assert [c["label"] for c in cites] == ["Video 12", "Video 13"]
    assert "[[1]]" in out and "[[2]]" in out and "Video 9" not in out and "40:00" not in out
    assert "Two at once [[1]][[2]]." in out


def test_labels_and_language():
    from lecturemap.answer import label, question_language
    assert [label(1), label(2), label(3), label(16), label(20), label(21)] == ["Intro 1", "Intro 2", "Video 1", "Video 14", "Video 18", "Bonus"]
    assert question_language("What is a retriever?") == "en"
    assert question_language("retriever kya hota hai aur kaise kaam karta hai") == "ur"


def test_fullwidth_brackets_are_accepted(monkeypatch):
    from lecturemap import answer
    srcs = [_src(16, 1251.0, 1310.0)]
    monkeypatch.setattr(answer.search_mod, "find", lambda *a, **k: ([{**s, "prefix": "p", "text_en": "x"} for s in srcs],
                                                                   {"low_confidence": False, "top_cos": 0.6}))
    monkeypatch.setattr(answer, "chat", lambda *a, **k: "Fine tuning is costly【Video 14 @ 20:51-21:50】.")
    r = answer.ask("What are the problems with fine tuning?")
    assert not r["not_covered"] and r["stats"]["valid"] == 1 and r["answer"] == "Fine tuning is costly[[1]]."


def test_cap_per_video_keeps_order_and_limits_top5():
    from lecturemap.search import cap_per_video
    hits = [{"video_id": v, "rank": i + 1} for i, v in enumerate("AAAABCA")]
    out = cap_per_video(hits, cap=2, top=5)
    assert [h["video_id"] for h in out[:4]] == ["A", "A", "B", "C"] and len(out) == len(hits)


def test_mmr_prefers_a_different_video_when_lambda_is_low():
    import numpy as np
    from lecturemap.search import mmr
    a, b = np.array([1.0, 0.0]), np.array([0.0, 1.0])
    hits = [{"video_id": "A", "score": 1.0, "_vec": a}, {"video_id": "A", "score": 0.9, "_vec": a},
            {"video_id": "B", "score": 0.8, "_vec": b}]
    assert [h["video_id"] for h in mmr(hits, lam=0.5, k=3)] == ["A", "B", "A"]
    assert [h["video_id"] for h in mmr(hits, lam=1.0, k=3)] == ["A", "A", "B"]


def test_split_camel_keeps_product_names():
    from lecturemap.search import split_camel
    q = "RecursiveCharacterTextSplitter vs LangChain TypedDict"
    assert split_camel(q, "split") == "recursive character text splitter vs LangChain typed dict"
    assert split_camel(q, "append").startswith("RecursiveCharacterTextSplitter recursive character text splitter vs LangChain")
    assert split_camel(q, "off") == q


def test_normalise_citations_bold_and_missing_number():
    from lecturemap.answer import normalise_citations
    srcs = [{"label": "Bonus", "start": 2521.0, "end": 2581.0}, {"label": "Video 6", "start": 1971.0, "end": 2030.0},
            {"label": "Video 9", "start": 1971.0, "end": 2030.0}, {"label": "Video 4", "start": 244.0, "end": 304.0}]
    out = normalise_citations("- **Bonus @ 42:01\u201143:01** - vision", srcs)
    assert out == "- [Bonus @ 42:01-43:01] - vision"
    assert normalise_citations("x [Video 4:04-5:04].", srcs) == "x [Video 4 @ 4:04]."
    # ambiguous (two sources contain 32:51): left alone, so verification drops it
    assert normalise_citations("y [Video 32:51-33:50]", srcs) == "y [Video 32:51-33:50]"


def test_lesson_clip_verification():
    from lecturemap.lesson import verify_clip, safe_window
    c = {"id": "c1", "video_id": "v", "video_no": 11, "title": "t", "embeddable": True, "label": "Video 9",
         "chapter": "Runnable Parallel", "kind": "main", "start": 900.0, "end": 1310.0, "peak_start": 1000.0,
         "duration": 3265}
    ok, note = verify_clip({"id": "c1", "start": "15:30", "end": "19:00", "card": "x"}, {"c1": c})
    assert note == "ok" and ok["start"] == 930 and ok["end"] == 1140
    bad, note = verify_clip({"id": "c1", "start": "10:00", "end": "12:00"}, {"c1": c})  # outside the span
    assert note != "ok" and (bad["start"], bad["end"]) == safe_window(c) == (900.0, 1310.0)
    assert verify_clip({"id": "c9", "start": "1:00", "end": "2:00"}, {"c1": c})[0] is None
    long = {**c, "start": 0.0, "end": 2000.0, "peak_start": 1500.0}
    s, e = safe_window(long)
    assert e - s == 360 and s <= 1480 <= e


def test_summary_point_verification():
    from lecturemap.summaries import supported, verify_point
    chunks = [{"start": 0.0, "end": 60.0, "chapter": "Intro", "full": "a retriever fetches relevant documents from a vector store", "text": ""},
              {"start": 50.0, "end": 110.0, "chapter": "Intro", "full": "then the documents go to the language model", "text": ""}]
    ok, note = verify_point({"t": "0:30", "point": "A retriever fetches relevant documents."}, chunks)
    assert note == "ok" and ok["t"] == 0.0
    assert verify_point({"t": "5:00", "point": "A retriever fetches documents."}, chunks)[0] is None  # outside the part
    assert verify_point({"t": "0:30", "point": "Kubernetes scales pods automatically."}, chunks)[0] is None  # words not there
    assert verify_point("just a string", chunks)[0] is None
    assert supported("documents go to the model", chunks[1]["full"])


def test_topic_source_range_is_the_excerpt_not_the_span(monkeypatch):
    from lecturemap import summaries
    chunks = tuple({"start": float(t), "end": float(t + 60), "text": " ".join(["w"] * 100)} for t in range(0, 600, 50))
    monkeypatch.setattr(summaries, "_chunks", lambda vid: chunks)
    span = {"video_id": "x", "start": 0.0, "end": 600.0, "peak_start": 300.0, "excerpt": ""}
    text, start, end = summaries._span_excerpt(span)
    assert start == 300.0 and end == 410.0  # 140 words = the peak chunk + part of the next, not the whole 0-600 span
    assert len(text.replace(" …", "").split()) == summaries.TOPIC_EXCERPT_WORDS


def test_topic_summary_drops_sentences_without_a_supported_citation(monkeypatch):
    from lecturemap import summaries as s
    src = {"id": "S1", "kind": "NOTE", "label": "Video 13", "video_id": "v", "video_no": 13, "title": "t",
           "chapter": "c", "start": 120.0, "end": 150.0, "chunk_index": "v@120", "text": "A retriever fetches documents",
           "check": "A retriever fetches relevant documents from a data source for the user query"}
    monkeypatch.setattr(s, "topic_sources", lambda topic: ([src], {"low_confidence": False}))
    monkeypatch.setattr(s, "_call", lambda *a, **k: {"points": [
        {"source": "S1", "sentence": "A retriever fetches relevant documents from a data source."},
        {"source": "S9", "sentence": "A retriever fetches relevant documents."},
        {"source": "S1", "sentence": "Retrievers greatly improve accuracy in production systems everywhere."}]})
    r = s.topic_summary("retrievers")
    assert [p["text"] for p in r["points"]] == ["A retriever fetches relevant documents from a data source."]
    assert r["summary"].endswith("[[1]]") and len(r["citations"]) == 1
    assert r["stats"]["proposed"] == 3 and len(r["stats"]["dropped"]) == 2


def test_lesson_refuses_only_weak_topics(monkeypatch):
    from lecturemap import lesson as L
    cands = [{"id": f"c{i}", "kind": "main", "label": "Video 12", "chapter": "x", "start": 60.0 * i, "end": 60.0 * i + 90,
              "excerpt": "vector store code"} for i in (1, 2)]
    sent = []

    def fake_chat(msgs, **k):
        sent.append(msgs[0]["content"])
        return '{"not_covered": true, "clips": []}'
    monkeypatch.setattr("lecturemap.groq_client.chat", fake_chat)
    monkeypatch.setattr(L, "candidates", lambda t: (cands, {"low_confidence": True}))
    r = L.build_lesson("What is Kubernetes?")
    assert r["not_covered"] and r["clips"] == [] and "weak matches" in sent[-1]
    # a confident topic never gets the refusal rule, so the model can't refuse it
    monkeypatch.setattr(L, "candidates", lambda t: (cands, {"low_confidence": False}))
    monkeypatch.setattr(L, "fallback", lambda c: [])
    with pytest.raises(KeyError):  # the stub candidates stop at clip top-up; only the prompt matters here
        L.build_lesson("vector stores")
    assert len(sent) == 2 and "weak matches" not in sent[-1]
