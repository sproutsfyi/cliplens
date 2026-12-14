"""Tests for the on-device engine. Uses a fake yt_dlp, so no network is needed.
MCP server tests run only when the `mcp` package is installed."""
import asyncio
import filecmp
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

from cliplens_engine import core  # noqa: E402

VTT = """WEBVTT

00:00:00.000 --> 00:00:02.000
We lost 40% of trials.

00:00:02.000 --> 00:00:04.500
It was an empty-state problem.
"""


class FakeYDL:
    info = {}
    downloads = []

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False):
        if isinstance(FakeYDL.info, Exception):
            raise FakeYDL.info
        return dict(FakeYDL.info)

    def download(self, urls):
        FakeYDL.downloads.append((urls, sorted(k for k in self.opts if k.startswith("write"))))
        out = Path(self.opts["outtmpl"].replace("%(id)s.%(ext)s", ""))
        if self.opts.get("writesubtitles") or self.opts.get("writeautomaticsub"):
            (out / "x.en.vtt").write_text(VTT, encoding="utf-8")


def install_fake():
    mod = types.ModuleType("yt_dlp")
    mod.YoutubeDL = FakeYDL
    mod.version = types.SimpleNamespace(__version__="test")
    sys.modules["yt_dlp"] = mod


class Engine(unittest.TestCase):
    def setUp(self):
        install_fake()
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["CLIPLENS_CACHE_DIR"] = self.tmp.name
        os.environ["CLIPLENS_MAX_MINUTES"] = "20"
        FakeYDL.downloads = []
        FakeYDL.info = {"id": "dQw4w9WgXcQ", "title": "Test ‮title", "duration": 95, "uploader_id": "@lab",
                        "language": "en", "subtitles": {}, "automatic_captions": {"en": [{}], "de": [{}]},
                        "view_count": 1200}

    def tearDown(self):
        self.tmp.cleanup()

    def test_transcript_tools_copy_is_identical(self):
        self.assertTrue(filecmp.cmp(ROOT / "skills/cliplens/scripts/transcript_tools.py",
                                    ROOT / "engine/cliplens_engine/transcript_tools.py", shallow=False))

    def test_platform_captions_then_cache(self):
        r = core.fetch("https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(r["transcript_source"], "platform_captions")
        self.assertEqual(r["segments"][1]["text"], "It was an empty-state problem.")
        self.assertEqual(r["metadata"]["title"], "Test title")
        self.assertEqual(r["ran_on"], "this computer")
        n = len(FakeYDL.downloads)
        again = core.fetch("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertTrue(again["cached"])
        self.assertEqual(len(FakeYDL.downloads), n)
        cache_files = list(Path(self.tmp.name).iterdir())
        self.assertEqual(len(cache_files), 1)
        self.assertNotIn("dQw4w9WgXcQ", cache_files[0].name)  # cache names are hashed

    def test_creator_captions_preferred(self):
        FakeYDL.info["subtitles"] = {"en-US": [{}]}
        self.assertEqual(core.fetch("https://youtu.be/dQw4w9WgXcQ")["transcript_source"], "creator_captions")

    def test_too_long_checked_before_any_download(self):
        FakeYDL.info["duration"] = 3600
        with self.assertRaises(core.ClipLensError) as e:
            core.fetch("https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(e.exception.code, "too_long")
        self.assertEqual(FakeYDL.downloads, [])

    def test_live_and_playlist_refused(self):
        FakeYDL.info["is_live"] = True
        with self.assertRaises(core.ClipLensError):
            core.fetch("https://youtu.be/dQw4w9WgXcQ")
        FakeYDL.info = {"_type": "playlist"}
        with self.assertRaises(core.ClipLensError):
            core.fetch("https://youtu.be/aaaaaaaaaaa")

    def test_no_captions_unknown_length(self):
        FakeYDL.info.update(automatic_captions={}, duration=None)
        with self.assertRaises(core.ClipLensError) as e:
            core.fetch("https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(e.exception.code, "no_captions")

    def test_instagram_login_message(self):
        FakeYDL.info = RuntimeError("login required: use --cookies")
        with self.assertRaises(core.ClipLensError) as e:
            core.fetch("https://www.instagram.com/reel/C1a2B3c4D5e/")
        self.assertEqual(e.exception.code, "needs_login")

    def test_url_allowlist(self):
        for bad in ("https://evil.com/v", "file:///etc/passwd", "https://www.youtube.com:8443/watch?v=dQw4w9WgXcQ",
                    "https://www.youtube.com/playlist?list=x", "https://www.instagram.com/stories/a/1/"):
            with self.assertRaises(core.ClipLensError):
                core.parse_url(bad)
        self.assertEqual(core.parse_url("vm.tiktok.com/ZMabc123/").url, "https://vm.tiktok.com/ZMabc123/")

    def test_one_fetch_at_a_time(self):
        core._LOCK.acquire()
        try:
            with self.assertRaises(core.ClipLensError) as e:
                core.fetch("https://youtu.be/dQw4w9WgXcQ")
            self.assertEqual(e.exception.code, "busy")
        finally:
            core._LOCK.release()

    def test_check_quotes_uses_cached_transcript(self):
        with self.assertRaises(core.ClipLensError):
            core.check_quotes("https://youtu.be/dQw4w9WgXcQ", ["x"])
        core.fetch("https://youtu.be/dQw4w9WgXcQ")
        r = core.check_quotes("https://youtu.be/dQw4w9WgXcQ",
                              ["It was an empty-state problem.", "It was an onboarding problem."])
        self.assertEqual((r["passed"], r["failed"]), (1, 1))
        self.assertEqual(r["results"][0]["link"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=2s")

    def test_doctor_reports_fixes(self):
        d = core.doctor()
        self.assertIn("fixes", d)
        self.assertEqual(d["max_video_minutes"], 20)


try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False


@unittest.skipUnless(HAVE_MCP, "mcp not installed")
class Server(unittest.TestCase):
    def test_tools_registered_and_errors_are_readable(self):
        install_fake()
        from cliplens_engine import server

        async def go():
            tools = await server.mcp.list_tools()
            names = {t.name for t in tools}
            self.assertEqual(names, {"cliplens_get_transcript", "cliplens_get_frames",
                                     "cliplens_check_quotes", "cliplens_doctor"})
            with self.assertRaises(Exception) as e:
                await server.cliplens_get_transcript("https://evil.com/x")
            self.assertIn("[invalid_url]", str(e.exception))
        asyncio.run(go())


if __name__ == "__main__":
    unittest.main()
