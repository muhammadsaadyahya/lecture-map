"""Playlist metadata and caption files via yt-dlp. Never downloads video or audio.

Everything is cached under data/; a cached file is never fetched again.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from . import config


def _ytdlp(*args: str) -> subprocess.CompletedProcess:
    exe = Path(sys.executable).with_name("yt-dlp.exe")
    cmd = [str(exe) if exe.exists() else "yt-dlp", "--skip-download", "--no-warnings", *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")


def playlist_meta(refresh: bool = False) -> list[dict]:
    """Return the slim per-video metadata list (cached in data/meta/videos.json)."""
    slim = config.META_DIR / "videos.json"
    if slim.exists() and not refresh:
        return json.loads(slim.read_text(encoding="utf-8"))

    full = config.META_DIR / "playlist_full.json"
    if refresh or not full.exists():
        res = _ytdlp("--ignore-errors", "-J", config.PLAYLIST_URL)
        full.write_text(res.stdout, encoding="utf-8")
    data = json.loads(full.read_text(encoding="utf-8"))

    videos = []
    for no, e in enumerate((e for e in data["entries"] if e), start=1):
        videos.append({
            "video_id": e["id"],
            "video_no": no,  # position in the playlist (stable id for evals)
            "series_no": series_no(no),
            "title": e["title"],
            "duration": e.get("duration") or 0,
            "upload_date": e.get("upload_date"),
            "embeddable": bool(e.get("playable_in_embed", True)),
            "channel": e.get("channel") or config.CHANNEL_NAME,
            "language": e.get("language"),
            "chapters": [
                {"title": c["title"], "start": float(c["start_time"]), "end": float(c["end_time"])}
                for c in (e.get("chapters") or [])
            ],
        })
    slim.write_text(json.dumps(videos, ensure_ascii=False, indent=1), encoding="utf-8")
    return videos


def series_no(playlist_no: int) -> int | None:
    """CampusX's own numbering ("Video 1".."Video 18"): the playlist opens with two
    unnumbered intro videos and ends with an unnumbered bonus (Ollama)."""
    return playlist_no - 2 if 3 <= playlist_no <= 20 else None


def fetch_captions(video_id: str, lang: str) -> Path | None:
    """Download one auto-caption track (json3) unless cached. Returns path or None.

    lang="hi" is the original auto-caption; lang="en" is YouTube's auto-translation,
    which YouTube often rate-limits (HTTP 429), so callers must treat it as optional.
    """
    out = config.CAPTIONS_RAW / f"{video_id}.{lang}.json3"
    if out.exists() and out.stat().st_size > 0:
        return out
    for attempt in range(3 if lang == "en" else 2):
        res = _ytdlp(
            "--write-auto-subs", "--sub-langs", lang, "--sub-format", "json3",
            "-o", str(config.CAPTIONS_RAW / "%(id)s.%(ext)s"),
            f"https://www.youtube.com/watch?v={video_id}",
        )
        if out.exists() and out.stat().st_size > 0:
            return out
        if "429" in res.stderr:
            time.sleep(20 * (attempt + 1))
        else:
            break
    return None


def parse_json3(path: Path) -> list[dict]:
    """json3 events -> [{start, duration, text}] with empty/newline-only events dropped."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    lines = []
    for ev in data.get("events", []):
        segs = ev.get("segs")
        if not segs:
            continue
        text = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
        if not text:
            continue
        lines.append({
            "start": round(ev["tStartMs"] / 1000, 2),
            "duration": round(ev.get("dDurationMs", 0) / 1000, 2),
            "text": text,
        })
    lines.sort(key=lambda l: l["start"])
    # Rolling auto-captions overlap; cap each line at the next line's start.
    for a, b in zip(lines, lines[1:]):
        a["duration"] = round(max(0.0, min(a["duration"], b["start"] - a["start"])), 2)
    return lines
