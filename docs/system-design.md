# System design: Video Shazam

Written Dec 15, 2026 with the `engineering:system-design` skill, and updated Dec 24, 2026 for the approved plan (ADR 0002 to 0004). This covers Phases 1 to 3: the laptop script, the benchmark, and the version hosted for friends. `docs/plan.md` says why; `AGENTS.md` holds the module contracts agents code against. Update this file in the same pull request as any change it describes.

## Requirements

### What it does

- Takes one shared link to a TikTok, Instagram Reel or YouTube Short, 60 seconds and 25 MB at most.
- Answers with one of three: **found** (title, season and episode, "about N minutes in"), **not sure** (up to 3 labeled guesses) or **not found** (with a reason). The rules are in `AGENTS.md` under "The three answers".
- Reports how long each stage took, so the benchmark can measure it.
- For friends: `/find link:<url>` in Discord, also when the laptop is off.

### How well it must do it

| Target | Number | Where it comes from | Status |
| --- | --- | --- | --- |
| Hosted, from `/find` to the answer | under 30 s | Decided Dec 24, 2026. Replaces the 2.5 second goal, because a sleeping server has to wake first | Measured in P3.14 |
| First reply in Discord | under 3 s | Discord's limit, met with a deferred reply | P3.9 |
| Longest a job may run | 90 s | Decided Dec 24, 2026 | P3.8 |
| Right title and episode on top, clips with dialogue | 70% or more | Pass rule in `AGENTS.md`, Benchmark rules | Checkpoints 2 and 3 |
| Decoys | none "found", at most 2 "not sure" | Same | Checkpoints 2 and 3 |
| Confident wrong answers | at most 1 | Same | Checkpoints 2 and 3 |
| Cost | $0 | Owner's budget | Allowance use reported in P2.7 |
| Load | 10 clips a day per friend, one at a time; 100 a day overall | Decided Dec 24, 2026 | P3.9 |

### Constraints

- One developer learning Python, building mostly with agents. Plain code beats clever code.
- Built and benchmarked on the laptop (bmn), with its RTX 4050 and ffmpeg. Friends use a hosted copy, which has no GPU. Cloud agents have neither, so every module must be testable with stubs.
- Free tiers only: OpenSubtitles at 20 downloads a day or fewer, Cloudflare's free plan, Azure for Students.
- Data terms (`docs/plan.md`, Data sources): one clip at a time for testing, never stored after the scan.

## Components

```
                 +-------------+
 link  -------> | link check  |  allowlist + private-address block (P1.15, P1.16)
                 +------+------+
                        v
                 +-------------+     temp folder, deleted after the scan
                 | downloader  | --> 16 kHz mono WAV (AudioClip)
                 +------+------+
                        v
                 +-------------+
                 | transcriber |  faster-whisper on the laptop,
                 +------+------+  Workers AI through the Worker when hosted
                        v
                 +-------------+       +-------------------+
                 |   search    | <---- | data/index.sqlite |
                 +------+------+       +---------+---------+
                        v                        ^
                 +-------------+                 | indexer (offline, laptop)
                 |  combiner   |    data/subtitles/*.srt <- opensubtitles.py
                 +------+------+    data/titles.csv
                        v
                 Result: found, not sure or not found + timings
```

The fingerprint engine joins in Phase 4 as a second input to the combiner. The link check comes first because the threat model's top risk is server-side request forgery, so every link and every redirect is checked before the downloader opens a connection.

## Contracts

### Inside the Python package

The module table in `AGENTS.md` is the source of truth.

`pipeline.py` has two ways in. `identify(url)` checks and downloads a link. `identify_audio(clip)` starts from audio that's already there: a file a friend sent, and later the listening app. The CLI, the benchmark and the server all call these two, so they can't drift apart. The tests for `check_link` are already written in `tests/test_link_safety.py`.

### Job API between the Worker and the server (P3.8)

```
Discord        Worker (Rust, Cloudflare)              Server (Python, Azure)
   | /find          |                                        |
   |--------------->| check signature, allowlist, limits     |
   |<-- deferred ---| (inside 3 s)                           |
   |                |---- POST /jobs (signed) -------------->| wakes, returns 202
   |                |                                        | download, convert
   |                |<--- /internal/transcribe (signed) -----| small audio
   |                |---- transcript ----------------------->| search, combine
   |                |<--- /internal/reply (signed) ----------| answer or failure
   |<-- edit reply -|                                        |
```

| Call | Carries | Answers |
| --- | --- | --- |
| `POST /jobs` | A job id and the link | 202 at once; the work goes on after it |
| `/internal/transcribe` | The job id and the shrunken audio | The transcript, in the shape of `Transcript` |
| `/internal/reply` | The job id, and the `Result` or an error code | That it arrived |

- **Signing:** an HMAC over the request with one shared secret, plus a timestamp. Unsigned, stale and replayed calls are refused. Python and Rust run the same test vectors, `tests/fixtures/hmac_vectors.json`.
- **The server never sees Discord.** The Worker keeps the token that edits the reply, stored under the job id. The server gets the job id and the link, with no user id.
- **The server always reports back** within 90 seconds, failures too, so nobody is left looking at "thinking".
- **Open, for P3.8:** the exact fields; how used calls are remembered when the server sleeps in between; and whether the server stays awake after the 202 until the job is done. Container Apps decides when to sleep, and that wasn't confirmed.

The app in Phase 5 extends this API (P5.2). It changes only through an ADR.

Error codes, for the job API and the friendly messages in Discord:

| Code | When |
| --- | --- |
| `unsafe_link` | The link check refused it. The message says why, never what an internal address returned |
| `clip_too_long` | Over 60 seconds, decided by the owner on Dec 24, 2026 |
| `file_too_big` | Over 25 MB, decided the same day |
| `rate_limited` | A friend's limit or the overall limit is hit. The Worker answers this itself |
| `download_failed` | yt-dlp or the platform failed |
| `transcription_failed` | Speech to text failed, or the day's free allowance is used up |
| `timeout` | The job ran past 90 seconds |

## The hosted version

| Piece | Runs on | Holds | Never holds |
| --- | --- | --- | --- |
| Worker | Cloudflare, free plan | Discord keys, the allowlist, the salt for hashed ids, daily counters, access to Workers AI, the shared secret | The index, or a clip after its transcript is made |
| Server | Azure Container Apps, minimum replicas 0 | The pipeline, a copy of `data/index.sqlite`, the shared secret | Any other key, user ids |
| Image | A private Azure Container Registry | The code and the index | Secrets |

- **Deploys** are done by hand from the laptop, by the owner. GitHub holds no keys and deploys nothing.
- **The index on the server** depends on OpenSubtitles' developer terms, which the owner reads in P1.18. If a server copy isn't allowed, this part stops for a new plan.
- **Blocked sites:** P3.6 tests 9 links from Azure before the real server is built. For a site that fails, a friend sends the saved video file, then the laptop downloads when it's on. Never account cookies or paid proxies.

### Does it fit the free allowances?

Allowances as read on Dec 24, 2026; they can change.

| Allowance | Free | Worst case at 100 clips a day |
| --- | --- | --- |
| Workers AI | 10,000 neurons a day, about 214 minutes of audio on Whisper turbo | 100 minutes, if every clip is 60 seconds |
| Container Apps CPU | 180,000 vCPU-seconds a month | 270,000 seconds of running, if every job takes the full 90 seconds |
| Container Apps memory | 360,000 GiB-seconds a month | The same 270,000 seconds, times the memory size |
| Workers requests | 100,000 a day | A few per clip |

So the server's worst case fits only at about half a vCPU, before counting the time it stays awake after a job. Real jobs should be much shorter. P3.6 measures memory and wake-up time, and P2.7 reports seconds per clip. Whether the monthly grant applies to student subscriptions is unconfirmed. If it doesn't, the time comes out of the $100 student credit, and the service gets disabled, not billed, when that runs out.

## Storage

| What | Where | Kept for | Committed? |
| --- | --- | --- | --- |
| Downloaded clip and WAV | OS temp folder, one per job | Deleted when the scan ends, even on error | Never |
| Subtitle files | `data/subtitles/` | Until the index is rebuilt from another source | Never |
| Dry-run manifest | `data/manifest.csv` | Until the subtitle downloads are done | Never |
| Title list | `data/titles.csv` | Permanent | Yes (P1.4) |
| Search index | `data/index.sqlite`, copied into the private server image | Rebuildable from `data/subtitles/` | Never |
| Cached transcripts for the benchmark | `data/`, one set per speech engine | Until the clip list changes | Never |
| Benchmark clip list | `benchmark/clips.csv` on the laptop | Permanent, local | Never |
| Benchmark reports | `benchmark/results/` | Permanent | Yes, titles and numbers only |
| Daily counters and open jobs | The Worker's key-value store, or a SQLite Durable Object if its free writes are too few (P3.9) | Counters a day; a job until its reply is sent | Never |
| Logs | stderr on the laptop; the hosts' own logs in Phase 3 | 14 days at most in Phase 3; P3.4 checks what each host allows | Never (see `docs/logging.md`) |

## Search index (SQLite)

ADR 0002 says why it's SQLite.

- **File:** `data/index.sqlite`, one full-text (FTS5) table. The laptop builds it; the server only reads it.
- **Rows:** one per 3-line window overlapping by 1 line, with the fields in `AGENTS.md`, Search index shape. A rebuild writes a new file and swaps it in, so it can't duplicate rows.
- **Shortlist:** about 50 windows that share words with the transcript. Match on any of the words, not all of them, or one misheard word would hide the right window.
- **Re-rank:** `rapidfuzz` compares the transcript with each window and gives the 0 to 1 score that becomes `Candidate.score`. Hits from the same title and episode within 10 seconds merge into one.
- **Safety:** FTS5 has its own query language (`OR`, `NEAR`, `*`, quotes). Every word from a transcript is quoted and passed as a bound parameter, so a clip can't change the query.
- **Size:** about 45,000 windows for 72 files.

## Where the time goes

The hosted target is under 30 seconds. There's no budget per stage yet, because the two biggest unknowns, waking the server and downloading from Azure, haven't been measured.

| Stage | Measured in | Notes |
| --- | --- | --- |
| Wake the server | P3.6 | Only for the first clip after a quiet spell. No figure was found |
| Download | P1.14, P3.6 | yt-dlp has to fetch the page, then the media. Audio-only formats help |
| Convert | P1.14 | ffmpeg |
| Transcribe | P2.2, P2.9 | faster-whisper on the laptop's GPU; Workers AI when hosted |
| Search and combine | P2.2 | About 50 windows to re-rank |

If it's too slow, options in order: audio-only formats, transcribing only the first 15 seconds, or keeping the server awake at busy hours if the allowance has room. Each one is a benchmark experiment (P2.6), not a guess.

The laptop has no speed target. The benchmark reports its times.

## Cost

The budget is $0, so the question isn't dollars per scan but how much of each free allowance a scan uses. P2.7 adds that to the benchmark report. The Whisper prices in `docs/plan.md` stay there as background. A subtitle license is still likely to be the biggest cost of a public app, which is Phase 6's question.

## Trade-offs

| Decision | Chosen | Gave up |
| --- | --- | --- |
| Dialogue first, fingerprints later | Cheap data, survives speed-ups (ADR 0001) | Clips with no speech fail until Phase 4 |
| One synchronous pipeline, no queue | Easy to read and debug | One request at a time per friend |
| SQLite with a re-rank (ADR 0002) | One file, no server, same engine everywhere | Typo tolerance in the first stage |
| Worker in front, server behind (ADR 0003) | Chat keys stay off the box that opens media | Two services and signed calls between them |
| A server that sleeps | $0 | The first clip after a quiet spell is slow |
| Rust for the Worker (ADR 0004) | Learning Rust | A second language to build, test and review |
| Discord (ADR 0004) | The owner's choice | A reply is due inside 3 seconds, so every answer is a deferred one |
| One subtitle file per title | Simple | Exact times, because versions differ. Answers are rounded to the minute |
| A DNS lookup function passed in to `check_link` | Testable without network, guards against DNS changing its answer | One more argument to pass |

## What to revisit as it grows

- A job queue, once friends regularly wait on each other.
- Splitting ffmpeg into its own container with no network and no secret, if the server ever holds more than the shared secret (threat model, second risk).
- Lining up subtitle versions, if the benchmark shows wrong times matter.
- The search engine, if the shortlist misses the right window too often (P2.6).
- Speech to text on the server or the laptop, if the Workers AI run fails the pass rule or its allowance runs out.
- The job API, once the listening app needs to send audio (P5.2).
