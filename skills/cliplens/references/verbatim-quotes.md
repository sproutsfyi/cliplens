# VERBATIM: quote and citation method

A quote is only shown if its words exist in the transcript. The script checks
this; the model never does it by eye.

| Step | What to do |
| --- | --- |
| **V**alue screen | Pick lines with a specific claim, number, definition, contrarian view, short story or memorable phrasing. Skip filler, greetings and generic advice. |
| **E**xact match | Run the check. `exact` passes. `ellipsis` passes when you removed words and marked the cut with `...`. `fail` never appears in the report. |
| **R**ange | Keep the start and end time the script returns. |
| **B**ounded | Under about 40 words. The script flags longer quotes; trim with `...`. |
| **A**ttribution | Speaker name only if said in the video or in the metadata; otherwise the account handle. Never guess. |
| **T**ier | Copy the transcript source tier. Speech-to-text and auto captions: flag numbers and names "check against the video". |
| **I**ntent tag | stat, expert claim, definition, story, contrarian take, how-to. |
| **M**ade ready to cite | Inline link, APA and MLA, plus one lead-in sentence for the user's draft. |

## Running the check

`quotes.json`:

```json
[
  {"id": "q1", "quote": "Most of our churn happened before day three."},
  {"id": "q2", "quote": "We stopped guessing ... and started asking the users who left."}
]
```

```bash
python3 scripts/transcript_tools.py quotes transcript.json quotes.json --url "<video url>"
```

Each result has `status` (`exact`, `ellipsis`, `fail`), `start`, `end`
(`mm:ss`), `link` (YouTube links jump to the second), `words`, and flags
`over_40_words`, `has_number`. A `fail` includes `closest` with the
transcript's real words: use those words and run the check again, or drop the
quote.

Matching ignores letter case, curly versus straight quotes, dash styles and
extra spaces. It does not ignore changed, added or missing words.

## Citation formats

Fill from metadata. Leave a field out rather than guess it.

- Inline: `As @handle put it in [their video](URL) (at 01:24): "quote."`
- APA 7: `Creator Name [@handle]. (Year, Month Day). *Title of video* [Video]. Platform. URL`
- MLA 9: `Creator Name. "Title of Video." *Platform*, uploaded by handle, Day Month Year, URL.`

TikTok and Instagram have no time links, so write the time in the text:
"(at 00:12)".

## Fair use reminders for the user

Keep quotes short, attribute them, link the source, and add your own analysis
around them. ClipLens does not give legal advice; for commercial use of long
excerpts, the user should check with the creator or counsel.
