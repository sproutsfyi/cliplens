# Contributing to ClipLens

Useful contributions: a video type the analysis handles badly, a caption format that fails to parse, or a clearer report section.

## Run the tests

```bash
python3 -m unittest discover -s tests -v
```

## Before you open a pull request

- Keep each pull request to one change, and say what it fixes.
- Skill scripts use only the Python standard library. The engine in `engine/` may use the packages listed in its own project file. Use made-up transcripts in tests, not other people's videos.
- Remove client names, API keys and private data from anything you post.
- Report security problems through [SECURITY.md](SECURITY.md), not a public issue.

By contributing you agree that your work is released under this repository's [MIT license](LICENSE).
