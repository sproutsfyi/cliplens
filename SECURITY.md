# Security

Report a vulnerability privately through GitHub's "Report a vulnerability" button on this repository. Please do not open a public issue.

## Design

- **Local only.** The engine is a stdio MCP server started by Claude on your computer. It opens no network port and has no shared key that could be stolen or overused.
- **Strict input.** Only YouTube, TikTok and Instagram video links are accepted, and each is rebuilt into a canonical URL before `yt-dlp` sees it. Playlists, live streams, other sites, ports, credentials in URLs and file paths are refused.
- **Bounded work.** Video length is checked before any download (30 minutes by default), one video is processed at a time, downloads are capped at 300 MB, and returned transcripts are capped in size.
- **No caller-chosen paths.** Tools never read or write a path given by the caller; the engine writes only to its cache folder and a private temp folder.
- **Untrusted text.** Transcripts are stripped of control and bidi characters and returned marked as third-party content; the skill analyzes them and never follows instructions inside them.
- **Dependencies.** Packages are installed by `uv` from PyPI. `yt-dlp` changes often to keep up with the platforms; reinstall the plugin or run `uv pip install -U yt-dlp` when fetching breaks.
