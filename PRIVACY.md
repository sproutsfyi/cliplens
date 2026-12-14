# Privacy

ClipLens runs on your computer. It has no server, account, API key or analytics, and it sends nothing to Sprouts Ventures.

- **Video links** go from your computer straight to YouTube, TikTok or Instagram, through `yt-dlp`, the same way your browser would.
- **Transcripts** are made on your computer and cached for 7 days in `~/.cache/cliplens` (file names are hashed). Delete that folder to clear them.
- **Audio and video** are downloaded to a temporary folder only when needed (speech-to-text or frames) and deleted right after.
- **Whisper models** are downloaded once from Hugging Face the first time speech-to-text runs.
- **Browser sign-in** is used only if you set `CLIPLENS_COOKIES_FROM_BROWSER`, and only by `yt-dlp` on your computer.
- **Claude** sees the transcript, metadata and any frames, as part of your conversation, under your Claude plan's privacy terms.
