"""Golden-set helper: read transcript English around a time, or grep a phrase across videos.
Independent of the retriever, so the answer key isn't biased by the system under test.

  python evals/tools/peek.py at <video_id> <mm:ss> [seconds, max 180]
  python evals/tools/peek.py grep "<regex>" [video_id]
"""
import json, re, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from lecturemap.glossary import fix_terms  # noqa: E402

def lines(vid):
    return json.loads((ROOT / "data" / "transcripts" / f"{vid}.json").read_text(encoding="utf-8"))["lines"]

def clock(s): s = int(s); return f"{s//3600}:{s%3600//60:02d}:{s%60:02d}" if s >= 3600 else f"{s//60}:{s%60:02d}"
def parse(t):
    v = 0
    for p in t.split(":"): v = v * 60 + int(p)
    return v

meta = {v["video_id"]: v for v in json.loads((ROOT / "data/meta/videos.json").read_text(encoding="utf-8"))}
def lab(vid):
    n = meta[vid]["video_no"]; return f"Video {n-2}" if 3 <= n <= 20 else ("Intro" if n <= 2 else "Bonus")

if sys.argv[1] == "at":
    vid, t0 = sys.argv[2], parse(sys.argv[3]); span = min(180, int(sys.argv[4]) if len(sys.argv) > 4 else 90)  # short excerpts only, never a whole video
    buf, start = [], None
    for l in lines(vid):
        if t0 <= l["start"] < t0 + span and l.get("en"):
            if start is None or l["start"] - start >= 20:
                if buf: print(f"[{clock(start)}] {fix_terms(' '.join(buf))}")
                buf, start = [], l["start"]
            buf.append(l["en"])
    if buf: print(f"[{clock(start)}] {fix_terms(' '.join(buf))}")
else:
    pat = re.compile(sys.argv[2], re.I); only = sys.argv[3] if len(sys.argv) > 3 else None
    for vid in meta:
        if only and vid != only: continue
        try: ls = lines(vid)
        except FileNotFoundError: continue
        hits = [l["start"] for l in ls if l.get("en") and pat.search(fix_terms(l["en"]))]
        if hits:
            # group hits closer than 90 s
            groups, g = [], [hits[0]]
            for h in hits[1:]:
                if h - g[-1] <= 90: g.append(h)
                else: groups.append(g); g = [h]
            groups.append(g)
            print(f"{lab(vid):9} {vid}  " + ", ".join(f"{clock(x[0])}-{clock(x[-1])}({len(x)})" for x in groups))
