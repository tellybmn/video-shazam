# System design: Video Shazam

Written Dec 15, 2026 with the `engineering:system-design` skill. This covers Phases 1 to 3 (laptop script, benchmark, bot) and sketches the web API that Phase 5 needs. `docs/plan.md` says why; `AGENTS.md` holds the module contracts agents code against. Update this file in the same pull request as any change it describes.

## Requirements

### What it does

- Takes one shared link to a TikTok, Instagram Reel or YouTube Short.
- Returns up to 3 candidate titles, each with a timestamp, a score from 0 to 1 and the engine that found it, plus whether the top answer is confident.
- Answers "not found" when nothing scores high enough (Phase 2 tunes the threshold).
- Reports how long each stage took, so the benchmark can measure it.

### How well it must do it

| Target | Number | Where it comes from | Status |
| --- | --- | --- | --- |
| Time from link to answer | under 2.5 s | Gemini's notes in `docs/plan.md` | A goal to test. The download may take longer than everything else |
| Top-1 accuracy on clips with dialogue | 70% or more | `docs/plan.md`, Benchmark plan | Checkpoint 2 |
| Decoys answered "not found" | most of the 10 | `docs/plan.md` | Checkpoint 2 |
| Cost per 1,000 scans | reported, no cap yet | `docs/plan.md`, Cost estimate | Measured in P2.7 |
| Users at once | 1 request at a time | Phase 3 scope (a few friends) | Revisit before Phase 5 |

### Constraints

- One developer learning Python, building mostly with agents. Plain code beats clever code.
- Runs on the laptop (bmn): RTX 4050, ffmpeg, local Meilisearch. Cloud agents have none of those, so every module must be testable with stubs.
- Free tiers only: OpenSubtitles at 20 downloads a day, Meilisearch community edition.
- Data terms (`docs/plan.md`, Data sources): one clip at a time for testing, never stored after the scan.

## Components

```
                 +-------------+
 link  -------> | link check  |  allowlist + private-address block (P1.15)
                 +------+------+
                        v
                 +-------------+     temp folder, deleted after the scan
                 | downloader  | --> 16 kHz mono WAV (AudioClip)
                 +------+------+
                        v
                 +-------------+
                 | transcriber |  faster-whisper, GPU or CPU (Transcript)
                 +------+------+
                        v
                 +-------------+       +-------------------------+
                 |   search    | <---> | Meilisearch "subtitles" |
                 +------+------+       +------------+------------+
                        v                           ^
                 +-------------+                    | indexer (offline)
                 |  combiner   |       data/subtitles/*.srt <- opensubtitles.py
                 +------+------+
                        v
                 Result: top 3 + confident + timings
```

The fingerprint engine joins in Phase 4 as a second input to the combiner. The link check is new in this design: the threat model's top risk is server-side request forgery, so every link and every redirect is checked before the downloader opens a connection.

## Contracts

### Inside the Python package

The module table in `AGENTS.md` is the source of truth. This design proposes two additions; each goes into that table in the pull request that builds it:

| Module | Function | Takes | Returns |
| --- | --- | --- | --- |
| `link_check.py` | `check_link(url, resolve)` | a link and a DNS lookup function | `CheckedLink(url, host, addresses)` or raises `UnsafeLinkError` |
| `pipeline.py` (P1.13) | `identify(url)` | a link | `Result` plus a `timings_s` dict with `download`, `transcribe`, `search`, `total` |

`identify` is the one function the CLI, the benchmark and the bot all call, so they can't drift apart. The tests for `check_link` are already written in `tests/test_link_safety.py`.

### Web API (Phase 5 sketch, not built yet)

The iPhone app needs the pipeline behind HTTP (P5.2). Written now so the Phase 1 types fit it later; it changes only through an ADR.

```
POST /v1/identify
Content-Type: application/json
{"url": "https://www.tiktok.com/@someone/video/123"}

200 OK
{
  "status": "found",                 // or "not_found"
  "confident": true,
  "candidates": [
    {"title_id": "tt0111161", "title": "...", "timestamp_s": 4512.3,
     "score": 0.91, "engine": "dialogue"}
  ],
  "timings_s": {"download": 1.1, "transcribe": 0.6, "search": 0.04, "total": 1.9}
}
```

| Status | When |
| --- | --- |
| 400 `unsafe_link` | The link check refused it. The message says why, never what an internal address returned |
| 413 `clip_too_long` | Over the length cap: 60 s, decided by the owner on Dec 24, 2026 |
| 429 `rate_limited` | Per-user or overall limit hit |
| 502 `download_failed` | yt-dlp or the platform failed |
| 504 `timeout` | The job ran past its time limit |

The screen-recording and microphone routes will post audio chunks to a second endpoint; that design waits for Phase 5.

## Storage

| What | Where | Kept for | Committed? |
| --- | --- | --- | --- |
| Downloaded clip and WAV | OS temp folder, one per job | Deleted when the scan ends, even on error | Never |
| Subtitle files | `data/subtitles/` | Until the index is rebuilt from another source | Never |
| Title list | `data/titles.csv` | Permanent | Yes (P1.4) |
| Search index | Meilisearch, `meili_data/` | Rebuildable from `data/subtitles/` | Never |
| Benchmark clip list | `benchmark/clips.csv` on the laptop | Permanent, local | Never |
| Benchmark reports | `benchmark/results/` | Permanent | Yes, titles and numbers only |
| Logs | stderr in Phase 1; a rotating file in Phase 3 | 14 days in Phase 3 | Never (see `docs/logging.md`) |

There's no database before Phase 3. If the bot needs one (allowed users, rate limits), SQLite on the laptop comes first, through an ADR.

## Search index (Meilisearch)

- **Index name:** `subtitles`. **Primary key:** `id`, built as `<title_id>-<window number>` so a re-import replaces rather than duplicates.
- **Documents:** one per 3-line window overlapping by 1 line (`AGENTS.md`, Search index shape).
- **Settings:** searchable attributes `text` only; filterable `title_id`, `year`; typo tolerance on with default settings; `matchingStrategy` left at `last` so partly misheard sentences still match.
- **Size:** 50 titles at about 1,500 lines each is about 37,500 documents; 500 titles is about 375,000. Both are small for Meilisearch on one machine.
- **Keys:** the master key stays in `.env`; the pipeline uses a search-only key. Meilisearch listens on `127.0.0.1` only, never on the network.
- **Scoring:** Meilisearch's ranking score (0 to 1, from `showRankingScore`) becomes `Candidate.score`. Results from the same title within 10 seconds of each other merge into one candidate.

## Latency budget for 2.5 seconds

Estimates for a 30-second clip on the laptop. Phase 2 replaces every number with a measurement.

| Stage | Budget | Notes |
| --- | --- | --- |
| Link check | 0.05 s | One DNS lookup |
| Download | 1.2 s | The biggest unknown. yt-dlp has to fetch the page, then the media. Audio-only formats help |
| Convert to WAV | 0.15 s | ffmpeg |
| Transcribe | 0.8 s | faster-whisper `large-v3-turbo` on the RTX 4050. On CPU it's several times slower, which is fine for tests but not this target |
| Search | 0.05 s | Meilisearch on a small index |
| Combine and reply | 0.05 s | |
| **Headroom** | 0.2 s | |
| **Total** | 2.5 s | |

If the download alone breaks the budget, options in order: request audio-only formats, transcribe only the first 15 seconds, start transcribing while the download streams. Each one is a benchmark experiment (P2.6), not a guess.

## Cost per 1,000 scans

```
cost per 1,000 = 1,000 x (transcription cost per clip + server time per clip x server price per second)
               + monthly fixed costs / scans per month x 1,000
```

| Piece | Laptop (Phases 1 to 3) | Hosted (Phase 5 option) |
| --- | --- | --- |
| Whisper | electricity only | $0.26 (Workers AI) to $0.33 (Groq) per 1,000 30-second clips, prices from `docs/plan.md` |
| Meilisearch | free, self-hosted | the server it runs on |
| Download bandwidth | home internet | to be measured |
| Subtitle license | free tier (private only) | likely the biggest cost for a public app |

P2.7 adds this calculation to the benchmark report from measured times.

## Trade-offs

| Decision | Chosen | Gave up |
| --- | --- | --- |
| Dialogue first, fingerprints later | Cheap data, survives speed-ups (ADR 0001) | Clips with no speech fail until Phase 4 |
| One synchronous pipeline, no queue | Easy to read and debug | One request at a time; a queue arrives with the bot if needed |
| Self-hosted Meilisearch | Free, typo-tolerant, simple API | The laptop has to be on |
| Local laptop, no cloud | Free GPU, data stays private | No uptime; friends can only use it while the laptop runs |
| A DNS lookup function passed in to `check_link` | Testable without network, guards against DNS changing its answer | One more argument to pass |

## What to revisit as it grows

- A job queue with timeouts once more than one person uses the bot at once.
- Sandboxing media processing in a throwaway container (threat model, second risk). Needed before anyone but the owner sends links, so it belongs in Phase 3.
- A hosted transcription fallback when the laptop is off.
- Moving the index to a server, and its admin key to a secrets manager, at Phase 5.
- The web API above, once the share-sheet extension exists.
