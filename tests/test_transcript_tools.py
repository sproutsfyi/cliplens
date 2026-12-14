import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "cliplens" / "scripts"
EXAMPLE = ROOT / "examples" / "01-saas-founder-short"
sys.path.insert(0, str(SCRIPTS))

import transcript_tools as tt  # noqa: E402
import fetch_local  # noqa: E402

VTT = """WEBVTT
Kind: captions

00:00:00.000 --> 00:00:02.500 align:start
<c>We</c><00:00:00.400><c> lost</c> 40% of trials

00:00:02.500 --> 00:00:04.000
We lost 40% of trials

00:00:02.600 --> 00:00:05.000
We lost 40% of trials before day three.

00:00:05.000 --> 00:00:07.000
It&#39;s an empty&#8209;state problem.
"""

SRT = """1
00:00:01,000 --> 00:00:03,200
Hello there,

2
00:00:03,200 --> 00:00:06,000
it’s the “empty-state” problem — again.
"""


def write(tmp, name, text):
    p = Path(tmp) / name
    p.write_text(text, encoding="utf-8")
    return str(p)


class Parse(unittest.TestCase):
    def test_vtt_tags_entities_and_rolling_duplicates(self):
        segs = tt.parse_cues(VTT)
        self.assertEqual(segs[0]["text"], "We lost 40% of trials")
        self.assertEqual(segs[1]["text"], "before day three.")
        self.assertEqual(segs[1]["start_ms"], 2600)
        self.assertEqual(segs[2]["text"], "It's an empty‑state problem.")
        self.assertEqual(len(segs), 3)

    def test_srt(self):
        segs = tt.parse_cues(SRT)
        self.assertEqual([s["start_ms"] for s in segs], [1000, 3200])

    def test_connector_json_and_plain_text(self):
        doc = tt.build(tt.load_segments(str(EXAMPLE / "engine-response.json")))
        self.assertTrue(doc["has_timestamps"])
        self.assertEqual(doc["segment_count"], 13)
        with tempfile.TemporaryDirectory() as tmp:
            doc = tt.build(tt.load_segments(write(tmp, "t.txt", "line one\nline two\n")))
            self.assertFalse(doc["has_timestamps"])
            with self.assertRaises(ValueError):
                tt.load_segments(write(tmp, "p.json", json.dumps({"status": "processing"})))

    def test_strips_bidi_controls(self):
        segs = tt.parse_json([{"start_ms": 0, "end_ms": 1, "text": "a‮b\u0007"}])
        self.assertEqual(segs[0]["text"], "ab")


class Quotes(unittest.TestCase):
    def setUp(self):
        self.idx = tt.Index(tt.build(tt.parse_cues(SRT)))

    def test_exact_across_segments_with_typography_folding(self):
        r = tt.check_quote(self.idx, '"Hello there, it\'s the "empty-state" problem - again."')
        self.assertEqual(r["status"], "exact")
        self.assertEqual((r["start"], r["end"]), ("00:01", "00:06"))

    def test_changed_word_fails_with_closest(self):
        r = tt.check_quote(self.idx, "it's the empty-state issue again")
        self.assertEqual(r["status"], "fail")
        self.assertIn("empty-state", r["closest"]["transcript_text"])

    def test_partial_word_does_not_match(self):
        self.assertEqual(tt.check_quote(self.idx, "ello there")["status"], "fail")

    def test_ellipsis_order_matters(self):
        self.assertEqual(tt.check_quote(self.idx, "Hello there ... again")["status"], "ellipsis")
        self.assertEqual(tt.check_quote(self.idx, "again ... Hello there")["status"], "fail")

    def test_flags(self):
        r = tt.check_quote(self.idx, " ".join(["word"] * 41))
        self.assertTrue(r["over_40_words"])

    def test_youtube_links(self):
        self.assertEqual(tt.youtube_link("https://youtu.be/dQw4w9WgXcQ", 61500),
                         "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=61s")
        self.assertEqual(tt.youtube_link("https://www.youtube.com/shorts/dQw4w9WgXcQ", 2000),
                         "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=2s")
        self.assertEqual(tt.youtube_link("https://www.tiktok.com/@a/video/1", 2000), "https://www.tiktok.com/@a/video/1")

    def test_cli_on_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "t.json"
            subprocess.run([sys.executable, str(SCRIPTS / "transcript_tools.py"), "normalize",
                            str(EXAMPLE / "engine-response.json"), "--out", str(out)], check=True,
                           capture_output=True)
            r = subprocess.run([sys.executable, str(SCRIPTS / "transcript_tools.py"), "quotes", str(out),
                                str(EXAMPLE / "quotes.json")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)  # the paraphrase fails
            data = json.loads(r.stdout)
            self.assertEqual((data["passed"], data["failed"]), (5, 1))
            committed = json.loads((EXAMPLE / "quote-check.json").read_text())
            self.assertEqual([x["status"] for x in committed["results"]], [x["status"] for x in data["results"]])


class FetchLocal(unittest.TestCase):
    def test_url_allowlist(self):
        self.assertEqual(fetch_local.check_url("youtu.be/dQw4w9WgXcQ"), "https://youtu.be/dQw4w9WgXcQ")
        for bad in ("https://evil.com/x", "https://www.youtube.com:444/watch?v=x", "file:///etc/passwd",
                    "https://u:p@www.tiktok.com/@a/video/1", "https://www.youtube.com/watch?v=a b"):
            with self.assertRaises(SystemExit):
                fetch_local.check_url(bad)

    def test_bad_lang_and_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fetch_local.main(["https://youtu.be/dQw4w9WgXcQ", "--out", tmp, "--lang", "english"]), 2)


if __name__ == "__main__":
    unittest.main()
