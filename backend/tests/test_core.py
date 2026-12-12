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
    s = fix_terms("In Lang Chan we use Olama, a pedantic model, Rag and hugging face json with Lama Index")
    assert s == "In LangChain we use Ollama, a Pydantic model, RAG and Hugging Face JSON with LlamaIndex"
    assert fix_terms("storage and dragging") == "storage and dragging"
