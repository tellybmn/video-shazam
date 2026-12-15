# Video Shazam

Identify the movie, TV show or YouTube video a short social clip (TikTok, Reels, YouTube Shorts) came from, with a timestamp.

**Status:** planning. No working code yet.

- [docs/plan.md](docs/plan.md): the full plan and the reasons behind it
- [docs/build-plan.md](docs/build-plan.md): every build step, who does it, and progress
- [AGENTS.md](AGENTS.md): the rules every coding agent follows (Claude Code reads it through [CLAUDE.md](CLAUDE.md))
- [docs/threat-model.md](docs/threat-model.md): what could go wrong and the fixes, worst first
- [docs/dev-process.md](docs/dev-process.md): how dev teams build software, and how this repo follows it
- [SECURITY.md](SECURITY.md): how to report a security problem

## How it works

- **Dialogue first:** transcribe the clip's speech with Whisper, then fuzzy-search the text against an index of subtitles. Speed-ups and pitch shifts barely change the words, so this survives the edits social clips go through.
- **Audio fingerprint later:** match the clip's audio peaks against reference audio (Panako or Apple's ShazamKit) for clips with no dialogue.
- **One engine, three ways in:** share a link first, then iPhone screen recording, then the microphone.

## Phases

1. Script on the laptop: link in, title and timestamp out, against 50 subtitle files.
2. Benchmark: 50 labeled real clips plus 10 decoys; measure accuracy, time and cost per clip.
3. Discord or Telegram bot for sharing links from a phone.
4. Fingerprint engine for clips with no dialogue.
5. iPhone app: share sheet, screen recording, microphone.
6. Settle data licenses and platform terms before any public bot or app.

## Folder layout

| Folder | What goes there |
| --- | --- |
| `docs/` | The plan and design notes |
| `src/video_shazam/` | The engine: downloader, transcriber, search, fingerprint, combiner |
| `benchmark/` | The labeled clip list and the benchmark script |
| `data/` | Local subtitle files and indexes (not committed) |
| `notebooks/` | Colab and Jupyter experiments |

## Public code, private service

The code is public so others can read it and learn from it. The app itself is a private learning project and doesn't run as a public service. YouTube's terms ban downloading and automated access without permission, OpenSubtitles limits free use, and fingerprinting needs licensed reference audio. See the Data sources and Risks sections of the plan.
