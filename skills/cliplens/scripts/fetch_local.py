#!/usr/bin/env python3
"""ClipLens local fetch for Claude Code (runs on the user's own computer).

  fetch_local.py URL --out DIR [--lang en] [--max-minutes 20] [--frames 6]
                 [--whisper-model small] [--cookies-from-browser BROWSER] [--keep-media]

1. Reads metadata and caption tracks with yt-dlp (manual captions first, then automatic).
2. No captions: downloads audio only and transcribes with faster-whisper.
3. --frames N: saves N still frames (three inside the first 3 seconds). Needs ffmpeg.
4. Deletes downloaded media afterwards unless --keep-media.

Writes DIR/transcript.json (same shape as `transcript_tools.py normalize`),
DIR/metadata.json and DIR/frames/*.jpg.

Exit codes: 0 ok, 2 bad link or too long, 3 yt-dlp missing, 4 faster-whisper
missing, 5 ffmpeg missing for frames, 6 fetch failed.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transcript_tools as tt  # noqa: E402

ALLOWED_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
    "tiktok.com", "www.tiktok.com", "m.tiktok.com", "vm.tiktok.com", "vt.tiktok.com",
    "instagram.com", "www.instagram.com", "m.instagram.com",
}
BROWSERS = {"chrome", "chromium", "firefox", "safari", "edge", "brave", "opera", "vivaldi"}


def check_url(url: str) -> str:
    url = url.strip()
    if len(url) > 500 or any(c.isspace() for c in url):
        raise SystemExit(_fail(2, "Only public YouTube, TikTok or Instagram video links are supported."))
    if "://" not in url:
        url = "https://" + url
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError:
        raise SystemExit(_fail(2, "That link could not be read.")) from None
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or host not in ALLOWED_HOSTS or p.username or port is not None:
        raise SystemExit(_fail(2, "Only public YouTube, TikTok or Instagram video links are supported."))
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    return url


def _fail(code: int, message: str) -> int:
    print(json.dumps({"ok": False, "exit": code, "message": message}), file=sys.stderr)
    return code


def ytdlp_cmd() -> list[str]:
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        raise SystemExit(_fail(3, "yt-dlp is not installed. Ask the user, then: pip install yt-dlp")) from None


def run(cmd: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--out", required=True)
    ap.add_argument("--lang", default="", help="preferred 2-letter language code")
    ap.add_argument("--max-minutes", type=int, default=20)
    ap.add_argument("--frames", type=int, default=0)
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--cookies-from-browser", default="", help="only with the user's consent")
    ap.add_argument("--keep-media", action="store_true")
    a = ap.parse_args(argv)

    url = check_url(a.url)
    if a.lang and not re.fullmatch(r"[a-z]{2}", a.lang):
        return _fail(2, "--lang must be a 2-letter code such as en or fr")
    max_minutes = max(1, min(a.max_minutes, 180))
    out = Path(a.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    media = out / "media"
    media.mkdir(exist_ok=True)
    base = ytdlp_cmd() + ["--no-playlist", "--no-warnings", "--restrict-filenames", "--no-exec"]
    if a.cookies_from_browser:
        if a.cookies_from_browser.lower() not in BROWSERS:
            return _fail(2, f"--cookies-from-browser must be one of {sorted(BROWSERS)}")
        base += ["--cookies-from-browser", a.cookies_from_browser.lower()]

    # 1. metadata
    meta_run = run(base + ["--dump-single-json", "--skip-download", "--", url], 120)
    if meta_run.returncode != 0:
        tail = (meta_run.stderr or "").strip().splitlines()[-1:] or ["unknown error"]
        hint = " Instagram often needs --cookies-from-browser (ask the user first)." if "instagram" in url else ""
        return _fail(6, f"Could not read the video: {tail[0][:200]}.{hint}")
    info = json.loads(meta_run.stdout)
    duration = info.get("duration")
    if duration and duration > max_minutes * 60:
        return _fail(2, f"The video is {int(duration // 60)} min long; the limit is {max_minutes} min (--max-minutes).")
    meta = {
        "title": info.get("title"), "author_handle": info.get("uploader_id") or info.get("channel_id"),
        "author_name": info.get("uploader") or info.get("channel"), "published_at": info.get("upload_date"),
        "duration_sec": duration, "url": info.get("webpage_url") or url, "platform": info.get("extractor_key"),
        "description": (info.get("description") or "")[:2000],
        "stats_as_reported": {"views": info.get("view_count"), "likes": info.get("like_count"),
                              "comments": info.get("comment_count")},
    }
    (out / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    # 2. captions
    langs = [l for l in (a.lang, info.get("language"), "en") if l]
    source, segments = None, []
    for kind, flag in (("creator_captions", "--write-subs"), ("platform_captions", "--write-auto-subs")):
        tracks = info.get("subtitles" if kind == "creator_captions" else "automatic_captions") or {}
        pick = next((k for l in langs for k in tracks if k == l or k.startswith(l + "-")), None)
        if not pick:
            continue
        for f in glob.glob(str(media / "*.vtt")):
            os.remove(f)
        r = run(base + ["--skip-download", flag, "--sub-langs", pick, "--sub-format", "vtt",
                        "-o", str(media / "subs.%(ext)s"), "--", url], 120)
        files = glob.glob(str(media / "*.vtt"))
        if r.returncode == 0 and files:
            segments = tt.parse_cues(Path(files[0]).read_text(encoding="utf-8", errors="replace"))
            if segments:
                source = kind
                break

    # 3. speech-to-text
    if not segments:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            return _fail(4, "No captions found. Speech-to-text needs faster-whisper: ask the user, then "
                            "pip install faster-whisper")
        r = run(base + ["-f", "bestaudio/best", "-o", str(media / "audio.%(ext)s"), "--", url], 600)
        audio = [f for f in glob.glob(str(media / "audio.*"))]
        if r.returncode != 0 or not audio:
            return _fail(6, "Could not download the audio for transcription.")
        model = WhisperModel(a.whisper_model, device="cpu", compute_type="int8")
        parts, _ = model.transcribe(audio[0], language=a.lang or None, vad_filter=True)
        segments = [{"start_ms": int(p.start * 1000), "end_ms": int(p.end * 1000), "text": tt._clean(p.text)}
                    for p in parts if p.text.strip()]
        source = "speech_to_text"

    doc = tt.build(segments)
    doc["transcript_source"] = source
    (out / "transcript.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")

    # 4. frames
    frames = []
    if a.frames > 0:
        if not shutil.which("ffmpeg"):
            return _fail(5, "Transcript saved, but frames need ffmpeg (brew install ffmpeg / apt install ffmpeg).")
        r = run(base + ["-f", "worst[ext=mp4]/worst", "-o", str(media / "video.%(ext)s"), "--", url], 600)
        video = glob.glob(str(media / "video.*"))
        if r.returncode == 0 and video:
            (out / "frames").mkdir(exist_ok=True)
            n = min(a.frames, 12)
            dur = float(duration or 30)
            times = [0.5, 1.5, 2.8][:n] + [dur * (i + 1) / (n - 2) * 0.95 for i in range(max(0, n - 3))]
            for t in sorted(set(round(x, 1) for x in times if x < dur)):
                target = out / "frames" / f"frame_{int(t * 10):05d}.jpg"
                run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(t), "-i", video[0], "-frames:v", "1",
                     "-vf", "scale=720:-2", str(target)], 60)
                if target.exists():
                    frames.append({"time": tt.mmss(t * 1000), "file": str(target)})

    if not a.keep_media:
        shutil.rmtree(media, ignore_errors=True)
    print(json.dumps({"ok": True, "transcript": str(out / "transcript.json"), "metadata": str(out / "metadata.json"),
                      "transcript_source": source, "segments": doc["segment_count"], "frames": frames}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
