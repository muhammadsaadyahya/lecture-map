"""Local ingestion CLI (never exposed over HTTP).

  python -m lecturemap.cli meta                       # cache playlist metadata
  python -m lecturemap.cli ingest --videos 14 15 16   # captions -> transcript -> chunks -> Qdrant
  python -m lecturemap.cli ingest --all
  python -m lecturemap.cli translate --videos 14      # fill English with Groq (cached), then re-index
  python -m lecturemap.cli search "what is a retriever"
  python -m lecturemap.cli summarize --all            # per-video summaries (map-reduce, cached; resumable)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time

from . import chunking, config, transcripts, youtube


def _pick(videos: list[dict], nos: list[int] | None, all_: bool) -> list[dict]:
    if all_:
        return videos
    if not nos:
        sys.exit("give --videos N [N ...] or --all")
    return [v for v in videos if v["video_no"] in set(nos)]


def cmd_meta(_):
    vids = youtube.playlist_meta(refresh=True)
    hours = sum(v["duration"] for v in vids) / 3600
    print(f"{len(vids)} videos, {hours:.1f} h, embeddable: {sum(v['embeddable'] for v in vids)}/{len(vids)}")


def index_video(v: dict, recreate: bool = False) -> int:
    from . import store
    transcripts.build(v, try_youtube_en=False)
    transcripts.attach_saved_english(v["video_id"])  # hand-saved YouTube English, if present
    t = transcripts.load(v["video_id"])
    chunks = chunking.chunk_video(v, t)
    (config.CHUNKS / f"{v['video_id']}.json").write_text(
        json.dumps(chunks, ensure_ascii=False, indent=0), encoding="utf-8")
    store.ensure_collection(recreate=recreate)
    store.delete_video(v["video_id"])
    return store.upsert_chunks(chunks)


def cmd_ingest(a):
    vids = _pick(youtube.playlist_meta(), a.videos, a.all)
    from . import store
    store.ensure_collection(recreate=a.recreate)
    for v in vids:
        t0 = time.time()
        fresh = not (config.CAPTIONS_RAW / f"{v['video_id']}.hi.json3").exists()
        try:
            n = index_video(v)
        except Exception as e:  # one bad video must not stop the rest
            print(f"#{v['video_no']:>2} {v['video_id']} FAILED: {e}")
            continue
        if fresh:
            time.sleep(8)  # be gentle with YouTube: one caption request every few seconds
        en = sum(1 for l in transcripts.load(v["video_id"])["lines"] if l.get("en"))
        print(f"#{v['video_no']:>2} {v['video_id']} {n:>3} chunks, english lines: {en}  ({time.time()-t0:.0f}s)  {v['title'][:60]}")


def cmd_translate(a):
    vids = _pick(youtube.playlist_meta(), a.videos, a.all)
    for v in vids:
        transcripts.build(v, try_youtube_en=False)
        n = transcripts.translate_missing(v["video_id"], limit_batches=a.max_batches)
        print(f"#{v['video_no']} translated {n} lines; re-indexing")
        index_video(v)


def cmd_summarize(a):
    from .groq_client import GroqUnavailable
    from .summaries import build_video_summary
    sys.stdout.reconfigure(encoding="utf-8")
    for v in _pick(youtube.playlist_meta(), a.videos, a.all):
        t0 = time.time()
        for attempt in range(a.wait + 1):
            try:
                s = build_video_summary(v["video_id"], force=a.force)
                break
            except GroqUnavailable as e:  # daily token quota (rolling): finished videos and calls are saved
                m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", str(e))
                if attempt == a.wait or not m:
                    sys.exit(f"stopped at #{v['video_no']}: {e}")
                h, mi, sec = (float(x) if x else 0.0 for x in m.groups())
                wait = h * 3600 + mi * 60 + sec + 20
                print(f"#{v['video_no']:>2} quota: waiting {wait / 60:.1f} min", flush=True)
                time.sleep(wait)
        st = s["stats"]
        print(f"#{v['video_no']:>2} {len(s['points'])} points, {st['map_kept']}/{st['map_proposed']} part points kept, "
              f"reduce {st['reduce']['kept']}/{st['reduce']['proposed']}  ({time.time()-t0:.0f}s)  {v['title'][:50]}")


def cmd_search(a):
    from .search import search
    sys.stdout.reconfigure(encoding="utf-8")
    moments, signal = search(a.query, top=a.top)
    if signal["low_confidence"]:
        print(f"low confidence: closest chunk cosine {signal['top_cos']:.3f} (the playlist may not cover this)")
    for m in moments:
        mm, ss = divmod(int(m["start"]), 60)
        print(f"[{m['score']:.3f}] #{m['video_no']} {mm}:{ss:02d}-{int(m['end'])//60}:{int(m['end'])%60:02d}  {m['chapter']}")
        print("   ", m["snippet"]["text_roman"][:160])
        if m["snippet"]["text_en"]:
            print("   ", m["snippet"]["text_en"][:160])


def main():
    p = argparse.ArgumentParser(prog="lecturemap")
    sub = p.add_subparsers(required=True)
    sub.add_parser("meta").set_defaults(fn=cmd_meta)
    for name, fn in (("ingest", cmd_ingest), ("translate", cmd_translate)):
        s = sub.add_parser(name)
        s.add_argument("--videos", type=int, nargs="*")
        s.add_argument("--all", action="store_true")
        s.set_defaults(fn=fn)
        if name == "ingest":
            s.add_argument("--recreate", action="store_true", help="drop and rebuild the collection")
        else:
            s.add_argument("--max-batches", type=int, default=None)
    s = sub.add_parser("summarize")
    s.add_argument("--videos", type=int, nargs="*")
    s.add_argument("--all", action="store_true")
    s.add_argument("--force", action="store_true", help="rebuild even if a summary of this version exists")
    s.add_argument("--wait", type=int, default=0, help="on a daily-quota stop, wait and retry up to N times")
    s.set_defaults(fn=cmd_summarize)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--top", type=int, default=3)
    s.set_defaults(fn=cmd_search)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
