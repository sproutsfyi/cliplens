#!/usr/bin/env python3
"""ClipLens transcript tools (standard library only, Python 3.9+).

  normalize INPUT [--out transcript.json] [--readable]
      Read the Sprouts connector's JSON, a Supadata-style JSON, SRT, VTT or plain
      text, and write {"segments": [...], "text": ..., "has_timestamps": bool}.

  quotes TRANSCRIPT QUOTES [--url VIDEO_URL]
      Check every quote in QUOTES (JSON list of {"id", "quote"}) against the
      transcript. Prints JSON results: exact | ellipsis | fail, with times.

Exit codes: 0 ok, 1 at least one quote failed, 2 bad input.
"""
from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

MAX_INPUT_BYTES = 20 * 1024 * 1024
_TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")
_CTRL = re.compile(r"[\u0000-\u0008\u000b-\u001f\u007f-\u009f​-‏‪-‮⁠-⁤﻿]")


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------
def _ms(match: re.Match) -> int:
    h, m, s, frac = match.groups()
    return ((int(h or 0) * 60 + int(m)) * 60 + int(s)) * 1000 + int(frac.ljust(3, "0")[:3])


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _CTRL.sub("", text)
    text = re.sub(r"<[^>]{0,200}>", "", text)  # VTT voice/style tags, inline timestamps
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_cues(raw: str) -> list[dict]:
    """SRT or VTT -> segments. Drops consecutive duplicate lines (rolling auto captions)."""
    segs: list[dict] = []
    blocks = re.split(r"\r?\n\s*\r?\n", raw.replace("﻿", ""))
    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            if "-->" in ln:
                left, _, right = ln.partition("-->")
                a, b = _TS.search(left), _TS.search(right)
                if not a or not b:
                    break
                text = _clean(" ".join(lines[i + 1:]))
                if text:
                    segs.append({"start_ms": _ms(a), "end_ms": _ms(b), "text": text})
                break
    out: list[dict] = []
    for s in segs:
        if out and s["text"] == out[-1]["text"]:
            out[-1]["end_ms"] = max(out[-1]["end_ms"], s["end_ms"])
            continue
        if out and s["text"].startswith(out[-1]["text"] + " ") and s["start_ms"] <= out[-1]["end_ms"] + 50:
            # rolling caption that repeats the previous line: keep only the new words
            s = {**s, "text": s["text"][len(out[-1]["text"]) + 1:]}
        out.append(s)
    return out


def parse_json(data) -> list[dict]:
    if isinstance(data, dict):
        if data.get("status") == "processing":
            raise ValueError("transcript is still processing; call the tool again first")
        for key in ("segments", "content"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            if isinstance(data.get("content"), str):
                return [{"start_ms": None, "end_ms": None, "text": _clean(data["content"])}]
            raise ValueError("no segments found in JSON")
    if not isinstance(data, list):
        raise ValueError("unsupported JSON shape")
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        text = _clean(str(item.get("text", "")))
        if not text:
            continue
        if "start_ms" in item:
            start, end = item.get("start_ms"), item.get("end_ms")
        elif "offset" in item:
            start = int(float(item.get("offset") or 0))
            end = start + int(float(item.get("duration") or 0))
        elif "start" in item:  # seconds (yt-dlp json3 style or whisper)
            start = int(float(item["start"]) * 1000)
            end = int(float(item.get("end", item["start"])) * 1000)
        else:
            start = end = None
        out.append({"start_ms": start, "end_ms": end, "text": text})
    return out


def load_segments(path: str) -> list[dict]:
    p = Path(path)
    if p.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("file is larger than 20 MB")
    raw = p.read_text(encoding="utf-8", errors="replace")
    stripped = raw.lstrip("﻿ \n\r\t")
    if stripped.startswith(("{", "[")):
        return parse_json(json.loads(stripped))
    if "-->" in raw:
        return parse_cues(raw)
    paras = [_clean(x) for x in re.split(r"\n\s*\n|\n", raw)]
    return [{"start_ms": None, "end_ms": None, "text": t} for t in paras if t]


def build(segments: list[dict]) -> dict:
    segs = [{"i": i, **s} for i, s in enumerate(segments)]
    return {
        "segments": segs,
        "text": " ".join(s["text"] for s in segs),
        "has_timestamps": bool(segs) and all(s["start_ms"] is not None for s in segs),
        "segment_count": len(segs),
    }


def mmss(ms) -> str:
    if ms is None:
        return ""
    s = int(ms) // 1000
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


# ---------------------------------------------------------------------------
# Quote checking
# ---------------------------------------------------------------------------
_FOLD = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
                       "“": '"', "”": '"', "„": '"', "″": '"',
                       "–": "-", "—": "-", "−": "-", " ": " "})


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_FOLD).lower()
    return re.sub(r"\s+", " ", text).strip()


def _strip_outer(q: str) -> str:
    q = q.strip()
    q = re.sub(r'^["\'“‘]+|["\'”’]+$', "", q).strip()
    return q


class Index:
    """Folded transcript text with a map from character offset to segment."""

    def __init__(self, doc: dict) -> None:
        self.segs = doc["segments"]
        parts, owners = [], []
        for s in self.segs:
            t = fold(s["text"])
            if parts:
                parts.append(" ")
                owners.append(s["i"])
            parts.append(t)
            owners.extend([s["i"]] * len(t))
        self.text = "".join(parts)
        self.owner = owners

    def seg_at(self, pos: int) -> dict:
        pos = max(0, min(pos, len(self.owner) - 1))
        return self.segs[self.owner[pos]]


def _word_bounded(text: str, start: int, end: int) -> bool:
    before = text[start - 1] if start > 0 else " "
    after = text[end] if end < len(text) else " "
    return not before.isalnum() and not after.isalnum()


def _find(idx: Index, needle: str, start: int = 0) -> int:
    pos = idx.text.find(needle, start)
    while pos != -1 and not _word_bounded(idx.text, pos, pos + len(needle)):
        pos = idx.text.find(needle, pos + 1)
    return pos


def youtube_link(url: str | None, ms) -> str:
    if not url or ms is None:
        return url or ""
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    vid = None
    if host == "youtu.be":
        vid = p.path.strip("/")
    elif host.endswith("youtube.com"):
        vid = (parse_qs(p.query).get("v") or [None])[0] or (p.path.split("/")[-1] if "/shorts/" in p.path else None)
    if vid and re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
        return f"https://www.youtube.com/watch?v={vid}&t={int(ms) // 1000}s"
    return url


def check_quote(idx: Index, quote: str, url: str | None = None) -> dict:
    q = _strip_outer(quote)
    words = len(re.findall(r"\w+", q))
    res = {"quote": q, "words": words, "over_40_words": words > 40, "has_number": bool(re.search(r"\d", q))}
    pieces = [fold(p).strip(" ,;:") for p in re.split(r"\.\.\.|…|\[\.\.\.\]", q)]
    pieces = [p for p in pieces if p]
    if not pieces or not idx.text:
        return {**res, "status": "fail", "reason": "empty quote or transcript"}

    first = _find(idx, pieces[0])
    while first != -1:
        pos, end, ok = first, first + len(pieces[0]), True
        for piece in pieces[1:]:
            nxt = _find(idx, piece, end)
            if nxt == -1 or nxt - end > 600:
                ok = False
                break
            end = nxt + len(piece)
        if ok:
            a, b = idx.seg_at(pos), idx.seg_at(end - 1)
            status = "exact" if len(pieces) == 1 else "ellipsis"
            return {**res, "status": status, "start_ms": a["start_ms"], "end_ms": b["end_ms"],
                    "start": mmss(a["start_ms"]), "end": mmss(b["end_ms"]),
                    "link": youtube_link(url, a["start_ms"]), "segment_range": [a["i"], b["i"]]}
        first = _find(idx, pieces[0], first + 1)

    return {**res, "status": "fail", "reason": "words not found in this order in the transcript",
            "closest": closest(idx, " ".join(pieces))}


def closest(idx: Index, needle: str) -> dict:
    words = idx.text.split(" ")
    n = max(1, len(needle.split(" ")))
    best, best_i = 0.0, 0
    target = needle
    step = max(1, n // 4)
    for i in range(0, max(1, len(words) - n + 1), step):
        cand = " ".join(words[i:i + n])
        r = difflib.SequenceMatcher(None, target, cand, autojunk=False).ratio()
        if r > best:
            best, best_i = r, i
    # refine around the best window
    for i in range(max(0, best_i - step), min(len(words), best_i + step + 1)):
        cand = " ".join(words[i:i + n])
        r = difflib.SequenceMatcher(None, target, cand, autojunk=False).ratio()
        if r > best:
            best, best_i = r, i
    char = len(" ".join(words[:best_i])) + (1 if best_i else 0)
    seg = idx.seg_at(char)
    # return the original (unfolded) words from the covering segments
    last = idx.seg_at(min(len(idx.text) - 1, char + len(" ".join(words[best_i:best_i + n]))))
    original = " ".join(s["text"] for s in idx.segs[seg["i"]:last["i"] + 1])
    return {"similarity": round(best, 2), "start": mmss(seg["start_ms"]), "transcript_text": original[:600]}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("normalize")
    n.add_argument("input")
    n.add_argument("--out")
    n.add_argument("--readable", action="store_true", help="print [mm:ss] text lines")
    q = sub.add_parser("quotes")
    q.add_argument("transcript")
    q.add_argument("quotes")
    q.add_argument("--url")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "normalize":
            doc = build(load_segments(args.input))
            if args.out:
                Path(args.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
            if args.readable:
                for s in doc["segments"]:
                    stamp = f"[{mmss(s['start_ms'])}] " if s["start_ms"] is not None else ""
                    print(f"{stamp}{s['text']}")
            else:
                print(json.dumps({"segment_count": doc["segment_count"], "has_timestamps": doc["has_timestamps"],
                                  "characters": len(doc["text"]), "out": args.out}))
            return 0

        src = args.transcript
        doc = json.loads(Path(src).read_text(encoding="utf-8")) if src.endswith(".json") else None
        doc = doc if isinstance(doc, dict) and "segments" in doc and all("i" in s for s in doc["segments"]) \
            else build(load_segments(src))
        quotes = json.loads(Path(args.quotes).read_text(encoding="utf-8"))
        if not isinstance(quotes, list):
            raise ValueError("quotes file must be a JSON list")
        idx = Index(doc)
        results = []
        for i, item in enumerate(quotes):
            text = item.get("quote", "") if isinstance(item, dict) else str(item)
            qid = item.get("id", f"q{i + 1}") if isinstance(item, dict) else f"q{i + 1}"
            results.append({"id": qid, **check_quote(idx, str(text), args.url)})
        passed = sum(r["status"] != "fail" for r in results)
        print(json.dumps({"passed": passed, "failed": len(results) - passed,
                          "timestamps": doc["has_timestamps"], "results": results}, ensure_ascii=False, indent=1))
        return 0 if passed == len(results) else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
