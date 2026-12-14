# ClipLens (Claude skill)

**Turn a YouTube, TikTok or Instagram link into analysis a growth team can use.** ClipLens is a free Claude skill by Sprouts Ventures. Paste a video link and it gets an accurate, timestamped transcript, then gives you a contextual summary, a beat map, growth-marketing insights, a claims ledger, a bank of exact quotes you can cite in a blog post, and, if you want, Hook, Body and CTA options for the content you plan to make next.

Everything runs on your own computer. Transcripts are made locally from the video's captions, or with speech-to-text when there are none. Nothing is sent to Sprouts Ventures, and there is no account, key or usage cap.

Claude cannot watch video, so ClipLens is built around getting the words right: it says where every transcript came from, and every quote it shows is checked word for word against the transcript.

[Worked example](examples/01-saas-founder-short) · [How transcripts work](skills/cliplens/references/transcripts.md) · [Quote method](skills/cliplens/references/verbatim-quotes.md) · [Privacy](PRIVACY.md) · [Security](SECURITY.md)

## What you get

| Section | What it holds |
| --- | --- |
| Summary | 3 to 5 sentences: the argument, the audience, the one takeaway for your goal |
| Beat map | Hook, setup, points, proof, turn and CTA with timestamps |
| Insights | Hook anatomy, retention structure, persuasion and proof, awareness stage, offer and CTA, reusable frameworks, gaps and counterpoints |
| Claims ledger | Every factual claim, its timestamp, and what evidence the video gives |
| Quote bank | Exact quotes with speaker, time, source tier and type, plus inline, APA and MLA citations |
| Synthesis | For 2 to 10 videos: where creators agree, where they differ, and the angle none covers |
| Content kit (on request) | Hooks, body and CTA for a blog post, Meta or TikTok ad, short video, long video, email or LinkedIn post |

ClipLens never invents quotes, numbers or results. Facts it does not have become bracketed slots such as `[your trial-to-paid rate]`.

## Install

ClipLens is a plugin with two parts: the skill (the method) and a small engine that runs on your computer (a local MCP server).

### 1. One-time setup on your computer

| Tool | Why | macOS | Windows |
| --- | --- | --- | --- |
| uv | Runs the engine and installs its Python packages | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `winget install astral-sh.uv` |
| Deno | YouTube needs a JavaScript runtime for yt-dlp | `brew install deno` | `winget install DenoLand.Deno` |
| ffmpeg | Speech-to-text audio and still frames | `brew install ffmpeg` | `winget install Gyan.FFmpeg` |

Optional, to make the first run fast (downloads the engine's packages once):

```bash
uvx --from "git+https://github.com/sproutsfyi/cliplens#subdirectory=engine" cliplens-engine --doctor
```

### 2. Add the plugin

**Claude Code**

```bash
/plugin marketplace add sproutsfyi/cliplens
/plugin install cliplens@sprouts
```

**Claude Desktop and Cowork**: download **[cliplens-plugin.zip](https://github.com/sproutsfyi/cliplens/releases/latest/download/cliplens-plugin.zip)**, then go to **Plugins** in the sidebar, click **Add**, then **Upload plugin**, and choose the zip.

Ask Claude "run cliplens doctor" to check the setup.

### claude.ai on the web and mobile

These run in the cloud, so nothing can run on your computer. Upload **[cliplens.zip](https://github.com/sproutsfyi/cliplens/releases/latest/download/cliplens.zip)** (the skill only) and paste a transcript or upload an SRT, VTT or TXT file. On YouTube, open the description, click **...more**, then **Show transcript**.

## How transcripts are made

1. Creator captions, if the video has them.
2. Platform captions (often automatic).
3. Speech-to-text with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on your CPU. The first run downloads the Whisper model (about 0.5 GB for `small`).

Transcripts are cached for 7 days in `~/.cache/cliplens`. Downloaded audio and video are deleted after use.

## Settings

Set these in the plugin's MCP settings (`.mcp.json` in Claude Code):

| Setting | Default | What it does |
| --- | --- | --- |
| `CLIPLENS_MAX_MINUTES` | 30 | Longest video ClipLens will fetch |
| `CLIPLENS_WHISPER_MODEL` | small | `base` is faster, `medium` is more accurate and slower |
| `CLIPLENS_COOKIES_FROM_BROWSER` | empty | Instagram often needs a signed-in session. Set to `chrome`, `safari`, `firefox`, ... to use your own browser's sign-in |

## Use it responsibly

Analyze videos you have a right to study, keep quotes short, credit and link the creator, and add your own thinking around them. Downloading from these platforms is limited by their terms, and because ClipLens runs as you, on your connection, those terms apply to your account. ClipLens does not download, re-upload or remove watermarks from anyone's video.

## Development

```bash
python3 -m unittest discover -s tests -v
```

Skill scripts use only the Python standard library (3.9+). The engine (`engine/`) needs Python 3.10+, `mcp`, `yt-dlp` and `faster-whisper`, which `uv` installs. Run it by hand with `uv run --project engine cliplens-engine --doctor`.

MIT License · Sprouts Ventures · https://sprouts.fyi
