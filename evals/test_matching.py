"""Tests for the eval matching rule and metrics. Run: python -m pytest evals"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_evals import is_relevant, score_ranking  # noqa: E402

M = [{"video_id": "a", "start": 100, "end": 200}, {"video_id": "b", "start": 500, "end": 600}]
C = lambda v, s, e: {"video_id": v, "start": s, "end": e}


def test_relevance_rule():
    assert is_relevant(C("a", 150, 210), M[0])          # overlaps
    assert is_relevant(C("a", 40, 70), M[0]) is False   # before, >30 s from start
    assert is_relevant(C("a", 75, 99), M[0])            # starts within 30 s
    assert is_relevant(C("b", 150, 210), M[0]) is False # other video


def test_metrics_count_each_moment_once():
    chunks = [C("x", 0, 60), C("a", 100, 160), C("a", 150, 210), C("b", 520, 580), C("y", 0, 1)]
    s3 = score_ranking(chunks, M, 3)
    assert s3["precision"] == 2 / 3 and s3["recall"] == 0.5 and s3["hit"] == 1.0 and s3["mrr"] == 0.5
    s5 = score_ranking(chunks, M, 5)
    assert s5["recall"] == 1.0 and s5["precision"] == 3 / 5
