# Build plan: Video Shazam

This is the step-by-step plan the agents build from and the orchestrator channel tracks. `docs/plan.md` explains why; this file says what to do, in what order, and who does it.

## How to use this file

- Every step has an id (`P1.3`), an owner, and a checkbox.
- The agent that finishes a step ticks its box **in the same pull request** as the work, and adds the PR number after it: `- [x] P1.3 ... (#12)`.
- A step marked **Owner** is done by Terrell, not an agent. The orchestrator reminds him of these.
- A phase's **Checkpoint** must pass before the next phase starts, except for the early steps named under "What can run at the same time". The orchestrator records the date and result under the checkpoint.
- Don't renumber steps. To add one, give it the next free number in its phase. To drop one, strike it through (`~~P2.4 ...~~`) and say why.

## Who does what

The owner agreed this split on Dec 24, 2026. Each step below names its builder in brackets at the end.

| Agent | Where it runs | Builds |
| --- | --- | --- |
| **Claude Code** | The laptop (bmn), with the RTX 4050 and ffmpeg | P1.6, P1.8, P1.9, P1.10, P1.11, P1.13, P1.16, P1.17, P1.19, P2.2, P2.3, P2.4, P2.7, P2.9, P3.8, P3.10, P3.11, and the server side of P3.13 |
| **Antigravity** | The laptop, through T3 Code or its own IDE | P1.1, P1.2, P1.5, P1.12, P2.8, P3.6, P3.7, P3.9, P3.12, P3.14, and the Worker side of P3.13 |
| **Claude Duet** | Cloud threads, started from the phone | No build step in Phases 1 to 3. It plans with Terrell, keeps this file current and starts work on the laptop |
| **Owner (Terrell)** | Anywhere | Accounts and keys, picking titles and clips, labeling the benchmark, deploys, merging PRs, legal and terms decisions |

- **The agent that didn't build a step reviews its pull request.** The owner merges. Claude Code's review of P3.9 is a security review.
- **Claude Code writes its own steps directly.** `$build-step` is for Antigravity's steps, as `AGENTS.md` says under "Building a step in T3 Code".
- Two agents never work on the same module at the same time. On the laptop each agent works in its own git worktree, one per step, as `AGENTS.md` describes under "One worktree per agent on the laptop".
- Where a step needs an account, a real download or a deploy, the agent prepares it and the owner runs it or watches.

### What can run at the same time

- **Now:** P3.6 and P3.7. P1.16 can start too, but P1.19 merges first.
- **After P1.19:** P1.1 and P1.2.
- **After P1.1 and P1.2:** P1.5, P1.6 and P1.12, plus one of P1.11 and P3.8 at a time. P1.17 follows P1.16.
- **Then:** P1.8, then P1.9. P1.10 once P1.17 is in. P2.8 once P1.8 is in.
- **Hosted, after Checkpoint 2:** P3.9 alongside P3.10, then P3.11. After those P3.12, P2.9, P3.13 and P3.14, in that order.
- **Early steps:** P2.8 may start before Checkpoint 1, and P3.6, P3.7 and P3.8 before Checkpoints 1 and 2. They don't depend on how accurate the engine is. No other step starts before its phase.
- **One dependency at a time:** P1.9 (`rapidfuzz`), P1.11 (`faster-whisper`), P1.17 and P1.10 (`yt-dlp`) and P3.8 (a web framework) all change `pyproject.toml` and `uv.lock`. Take them one after another, in any order their needs allow: the next one starts when the last one is merged. A step that turns out to need a new dependency joins this queue.
- **Never together:** P1.16, P1.17 and P3.13 (all change `link_check.py`); P1.12 and P2.3 (`combiner.py`, so P2.3 starts after P1.12 is merged); P2.2, P2.7 and P2.9 (`benchmark/run.py`); P3.7, P3.9, P3.12 and the Worker side of P3.13 (`worker/`); P3.8 and the server side of P3.13 (`server.py`).

## Phase 0: Setup

Goal: every agent can open the repo, read the rules and run the (empty) tests.

- [x] P0.1 Create the private repo with README and plan (Claude Duet)
- [x] P0.2 Write `AGENTS.md`, `CLAUDE.md` and this build plan (Claude Duet)
- [ ] P0.3 **Owner:** connect the repo in Antigravity and in Claude Code on the laptop, and check both see `AGENTS.md`
- [x] P0.4 Add `pyproject.toml` with project metadata, `pytest` and `ruff` config, and `[dev]` extras; add `tests/test_smoke.py` that imports the package (Duet) (#3)
- [x] P0.5 Add a GitHub Actions workflow that runs `ruff check` and `pytest` (default tests only) on every PR (Duet) (#3)
- [x] P0.6 Add `.env.example` with the OpenSubtitles and Whisper settings (Claude Duet). P1.19 took out the search server's settings; later steps add their own
- [ ] P0.7 **Owner:** install Python 3.11+, ffmpeg, Rust with the WebAssembly target, Node (for Cloudflare's `wrangler` tool) and the Azure CLI on the laptop; Claude Code checks each runs and records versions in `README.md` (Claude Code)
- [x] P0.8 Add the Antigravity hand-off skill in `.claude/skills/handoff-to-antigravity` (Claude Duet)
- [x] P0.9 Prepare the repo to go public: rules for text from strangers, keep `benchmark/clips.csv` local, threat model and dev-process docs, PR template, `SECURITY.md`, Dependabot config (Claude Duet)
- [ ] P0.10 **Owner:** make the repo public, then in Settings: a ruleset on `main` (require a pull request and the CI check, block force pushes, no bypass), secret scanning with push protection, Dependabot alerts, CodeQL default setup, private vulnerability reporting, and approval for workflows from all outside contributors. The two CI checks to require are **Lint and tests** and **Secrets and repo hygiene**; they appear in the ruleset's list after CI has run once
- [x] P0.11 Add pre-commit hooks (ruff, gitleaks, no data files), the uv lockfile, the link-check safety tests, the design, testing, logging and ADR docs, and the skills map in `AGENTS.md` (Claude Duet) (#3)

**Checkpoint 0:** a fresh clone on the laptop passes `pytest` and `ruff check`, and CI passes on a PR.

## Phase 1: Laptop script

Goal: `python -m video_shazam.cli "<link>"` prints the right title, season and episode, and about how many minutes in, for a hand-picked clip.

- [x] P1.1 Write `types.py`: `AudioClip`, `Transcript`, `Candidate` (with `season` and `episode`, empty for movies), `Result` as `(status, top, reason)` with status `found`, `not_sure` or `not_found`, plus `DownloadError` and `TranscriptionError`. Frozen dataclasses; a score outside 0 to 1 or an unknown status is refused. Needs P1.19 (Antigravity) (#17)
- [x] P1.2 Write `config.py` that reads settings from `.env`, with a clear error for a missing one. Defaults match `.env.example`. Needs P1.19 (Antigravity) (#16)
- [ ] P1.3 **Owner:** make a free OpenSubtitles account and API key; put them in `.env` on the laptop
- [ ] P1.4 **Owner:** fill `data/titles.csv` with the 72 rows: 48 movies, Suits season 1 and Shameless (US) season 1. Columns: `file_id, kind, title, year, imdb_id, series_imdb_id, season, episode, episode_title`. Each episode has its own IMDb id. This file is committed; subtitles are not
- [ ] P1.18 **Owner:** read OpenSubtitles' developer terms in a browser and record here what they say about storing files, indexing them, naming the source, and keeping an index on a server. The page refused automated reading, so none of that is known yet. If a server copy isn't allowed, the hosted part of Phase 3 stops for a new plan
- [ ] P1.5 Write `srt.py`: parse an `.srt` file into lines with start and end seconds, and group them into 3-line windows overlapping by 1 line. Strip bracketed sound notes, speaker names at the start of a line, music lines and tags. Test with a made-up `.srt`. Needs P1.1 (Antigravity)
- [ ] P1.6 Write `opensubtitles.py` in two parts. First a search-only dry run that picks the most-downloaded English file for each row of `titles.csv` and writes `data/manifest.csv` for the owner to review, with nothing downloaded. Then the downloads: stop at the quota the API reports and never go over 20 a day, skip files already there, resume the next day. Needs P1.1 and P1.2; the dry run needs P1.3 and P1.4, and downloads also need P1.18 (Claude Code)
  - The free quota is unconfirmed: one help page says 20 a day, another 10. Whether the download response reports what's left is from memory, so check it
- [ ] P1.7 **Owner:** review the manifest, then run P1.6 daily until all 72 subtitle files are in `data/subtitles/` (4 to 8 days)
- [ ] P1.8 Write `indexer.py`: build `data/index.sqlite` from the windows of P1.5 and `titles.csv`, with the index shape in `AGENTS.md`. A rebuild replaces and never duplicates. Tests build a temp SQLite file from 2 made-up titles, and confirm CI's Python has FTS5. Needs P1.1 and P1.5 (Claude Code)
- [ ] P1.9 Write `search.py`: an FTS5 shortlist of about 50 windows, then a `rapidfuzz` re-rank to a score from 0 to 1. Merge hits within 10 seconds, and return every hit that's left, best first, with season and episode. Don't cut the list to 3: the best 3 can all be one title, which would hide a close rival from the combiner. Words from the transcript are quoted, never run as a query. Ask the owner for `rapidfuzz` first. Needs P1.8 (Claude Code)
- [x] P1.16 Tighten `link_check.py` before P1.10 uses it, from the separate review on Dec 24, 2026. Return a clean link built from the checked host, path and query, with no port or `#` part. Refuse any link with a non-ASCII character. Raise `UnsafeLinkError` for input that isn't text. Say in `check_link`'s docstring that the caller must check every redirect and connect only to `addresses`. Add tests for: an unlisted subdomain, a trailing dot, a NUL character, a private address listed before a public one, the returned `url` and `addresses`, no link in the logs, no leaks from port, invalid-IP or DNS errors, and the exact contents of `ALLOWED_HOSTS`. Update the `link_check.py` row in `AGENTS.md` if the contract changes (Claude Code) (#15)
  - `m.tiktok.com` links stay refused, as the owner decided on Dec 24, 2026. Don't add it to `ALLOWED_HOSTS`, and add a test that it's refused
- [ ] P1.17 Give the video files' hosts their own short list in `link_check.py`, as the owner decided on Dec 24, 2026. The sites serve the files from other hosts (such as `*.googlevideo.com`, `*.tiktokcdn.com` and `*.cdninstagram.com`), so add a separate check for those with every check `check_link` makes, and only letters, digits, hyphens and dots in the host. A link someone shares still only gets `ALLOWED_HOSTS`. Entries that cover subdomains match on a dot boundary: the host ends with `.googlevideo.com`. Add tests for: a real subdomain, `evilgooglevideo.com`, `googlevideo.com.evil.example`, a private address behind an allowed host, and a video host refused as a shared link. Confirm the hosts with one real download per site on the laptop: ask the owner for one link per site and for yt-dlp as a new dependency first. Note every host yt-dlp contacts. If it needs one that's on neither list, such as a site's own API host, don't add it to either: name it in the pull request and ask the owner about a third list, for API hosts, with the same checks. The repo is public, so write down only endings such as `.googlevideo.com`, never full hostnames or links. Needs P1.16 (Claude Code)
- [ ] P1.10 Write `downloader.py`: yt-dlp plus ffmpeg to a 16 kHz mono WAV in a temp folder, with `DownloadError` on failure. Needs P1.1, P1.2, P1.16 and P1.17. Call `check_link` on the shared link. Take one video only, and refuse playlists and channels. Clips can be 60 seconds at most, as the owner decided on Dec 24, 2026: read the length from yt-dlp's metadata and refuse a longer clip, or one with no length, before any media is downloaded. Cap the file at 25 MB too, as the owner decided the same day, and stop the download as soon as it goes over, because a site can leave the size out or get it wrong. Check the real length again after decoding. Turn off yt-dlp's generic extractor, put a time limit on the DNS lookup, and never log a `CheckedLink` (Claude Code)
  - **Every connection has to be checked, not only the first link.** An allowed link can lead elsewhere: `youtube.com/redirect?q=...` passes `check_link`. yt-dlp also follows redirects and looks up addresses by itself. One way to hold it to the checked addresses is a small proxy on `127.0.0.1`, set as yt-dlp's `proxy`, that answers only `CONNECT` on port 443, checks each host against the approved lists in `link_check.py` and connects only to an address that passed. Give ffmpeg only files that are already downloaded. Test that a redirect to a host off the lists, and a host that resolves to a private address, are both refused
- [ ] P1.11 Write `transcriber.py`: faster-whisper on GPU when available, CPU otherwise; model name from config. Voice filter on, drop low-confidence segments, report the language. Ask the owner for `faster-whisper` first. Needs P1.1 and P1.2 (Claude Code)
- [ ] P1.12 Write `combiner.py` with the three answers, as `AGENTS.md` describes under "The three answers": the starting thresholds, the word-count and language checks, and naming both episodes when the top two are from the same show. It gets the full list from search, measures the lead against the best other title anywhere in it, and only then picks up to 3 to show, one per movie or episode. Every rule gets a test, ties and empty input too, and so does a close rival that sits below 3 hits from the top title. Needs P1.1 (Antigravity)
- [ ] P1.13 Write `pipeline.py` with `identify(url)` and `identify_audio(clip)`, and `cli.py` that calls it and prints the answer with the time for each stage. A test checks that no link reaches the logs. Needs P1.9 to P1.12 (Claude Code)
- [x] P1.15 Write `link_check.py` so `tests/test_link_safety.py` passes unchanged: https only, allowlisted hosts, refuse private and link-local addresses. Do it before P1.10, which must call it on every redirect (Duet) (#8)
- [ ] P1.14 **Owner:** find 5 clips from indexed titles and try them with Claude Code; note which worked in the PR. Needs P1.7 and P1.13
- [x] P1.19 Record the plan approved on Dec 24, 2026: decision records 0002 (SQLite), 0003 (Worker and Azure) and 0004 (Discord and Rust), and the contracts and docs that follow from them (Claude Code) (#14)

**Checkpoint 1:** at least 3 of the 5 hand-picked clips return the right title in the top 3. Record the result and the timings here.

## Phase 2: Benchmark

Goal: a number for accuracy, speed and cost, and a list of what fails.

- [ ] P2.1 **Owner:** find 50 clips with a mix of edits (plain, sped up, pitched, music over dialogue, no dialogue): 30 from the movies, 10 from Suits, 10 from Shameless. Add 10 decoys that aren't in the library, 3 of them from season 2 of those shows. Do a starter set of 20 first. Fill `benchmark/clips.csv` on the laptop, with `file_id` and `split` (never committed; columns in `benchmark/clips.example.csv`)
- [ ] P2.8 Write `benchmark/label_helper.py`: type a line you heard, and it suggests the episode and minute from the local subtitles. Tests use a made-up index. Needs P1.8 (Antigravity)
- [ ] P2.2 Write `benchmark/run.py`: run every clip through the pipeline and write a dated report to `benchmark/results/` with the metrics in `AGENTS.md`, per split and with no links in it. Cache transcripts in `data/`, one set per speech engine, never the clip. A switch picks the engine: faster-whisper now, Workers AI once P2.9 adds it. Needs P1.13 (Claude Code)
- [ ] P2.3 Tune the thresholds of the three answers on the `tune` split, and report on the `report` split. It changes `combiner.py`, so it starts after P1.12 is merged. Needs P2.2 and the starter 20 of P2.1 (Claude Code)
- [ ] P2.4 Run the first benchmark and write a short summary of failures by edit tag. Check the pass rule and record it below. Needs all of P2.1, and P2.3 (Claude Code)
- ~~P2.5 Grow the index toward 500 titles at 20 subtitle files a day~~ Dropped Dec 24, 2026: the library stays at 72 files until Checkpoint 2 passes
- [ ] P2.6 Try one improvement at a time, each with a benchmark run: a larger Whisper model, a bigger subtitle window, a longer shortlist, or another search engine such as Meilisearch (Claude Code; Antigravity for notebook experiments)
- [ ] P2.7 Add free-allowance use to the report: Workers AI audio minutes and server seconds per clip, against the daily and monthly allowances. It replaces cost per 1,000 clips, because the budget is $0. Needs P2.2 (Claude Code)
- [ ] P2.9 Run the benchmark with Workers AI speech to text and write `benchmark/results/<date>-workers-ai.md`. The laptop calls Workers AI's own REST API from `benchmark/workers_ai.py`, not the Worker, so the Worker needs no exception for it. Use the same model, settings and shrunken audio (`audio_pack.py`) as the hosted path, and check the made-up response in `tests/fixtures/workers_ai_response.json` that the Worker's tests also read. Transcribe each clip once, then use the cache, and stop when the day's free allowance runs out. Needs P2.2, P3.9, P3.10 and P2.10 (Claude Code)
- [ ] P2.10 **Owner:** make a Cloudflare API token that can use Workers AI and nothing else, and put it and the account id in the laptop's `.env`. Delete the token when the benchmark no longer needs it

**Checkpoint 2:** the faster-whisper run meets the pass rule, measured on the `report` half for clips with dialogue:

- the right title and episode on top for at least 70%
- no decoy answered "found", and at most 2 "not sure"
- at most 1 confident wrong answer

That half has about 25 clips with a right answer, so one clip moves the score about 4 points. If it fails, P2.6 continues, and only P3.6, P3.7 and P3.8 of Phase 3 may go ahead.

## Phase 3: Hosted for friends

Goal: Terrell and a few friends can type `/find` in Discord on their phones and get an answer, also when the laptop is off. ADR 0003 and 0004 say why it's built this way.

P3.6, P3.7 and P3.8 can start before Checkpoints 1 and 2. The rest wait for Checkpoint 2. Deploys are done by hand from the laptop, by the owner. The numbers aren't in build order; follow what each step needs.

- [ ] P3.1 **Owner:** make the Discord application (Discord was chosen on Dec 24, 2026). Keys go in through the tools' own prompts, never in chat or the repo
- ~~P3.2 Write `bot.py`, a bot that runs on the laptop~~ Replaced Dec 24, 2026 by P3.6 to P3.14
- ~~P3.3 Add basic limits~~ Folded into P3.9: allowed users only, 60 seconds and 25 MB at most, 10 clips a day each and one at a time, 100 a day overall, and a friendly error for unsupported links
- [ ] P3.4 Log each request's timing and result (no audio, no link, no user data beyond a hashed id) so the benchmark can learn from real use. It applies to the Worker and the server: built as part of P3.8 and P3.9, and checked in P3.14
- [ ] P3.6 Azure download test, in `spikes/azure-download/`: a throwaway container with only the download tool. The owner picks 9 links across the three sites and runs them twice, a day apart. Write pass or fail per site, wake-up time and memory in `RESULT.md`, with no links. Delete the app afterwards. Needs the owner's Azure for Students account, and the owner watching (Antigravity)
  - It tests downloads from links the owner chose, so it doesn't need `link_check.py`, but nothing in it is reused in the real server
- [ ] P3.7 Rust "hello" Worker in `worker/`: check a Discord-style signature, make one speech-to-text call, do one read and write in a SQLite Durable Object. Measure the build size and CPU time and write them in `worker/README.md`. Add a `worker` job to CI with `cargo test` and `cargo clippy`. Put `.dev.vars`, `.wrangler/` and `target/` in `.gitignore` first, and commit no account id. Needs P0.7 and the owner's Cloudflare account (Antigravity)
- [ ] P3.8 Write `signing.py` and `server.py`: the job API in `docs/system-design.md`, with the pipeline stubbed. Unsigned, stale and replayed calls are refused, and every job reports back by the deadline sent with it, 90 seconds after the Worker started it, failures too. Put the test vectors in `tests/fixtures/hmac_vectors.json` for the Worker to share. Ask the owner for the web framework first. Needs P1.1 and P1.19 (Claude Code)
- [ ] P3.9 Write the full Worker: the `/find` command, the allowlist, the limits, `/internal/transcribe` and `/internal/reply`, with all Discord code in one file. Daily counters and open jobs go in one SQLite Durable Object, and jobs expire, as `docs/system-design.md` describes under "Jobs and limits". Tests: bad signature, a user off the list, a burst of 100, the 11th clip of the day, two commands from one friend at the same moment, an unsigned internal call, and a reply that never repeats the link. For expiry: a job with no answer closes after 120 seconds, the friend sees the message and can send another clip, and a late reply or late audio is refused and changes nothing. Needs P3.7, the vectors from P3.8 and Checkpoint 2 (Antigravity; Claude Code does a security review)
- [ ] P3.10 Write `transcriber_remote.py` and `audio_pack.py`: shrink the audio, send it to the Worker, and return the same `Transcript` the local transcriber does. Tests: the Worker stubbed, the size cap, and how errors come back. Needs P3.8 and P1.11 (Claude Code)
- [ ] P3.11 Write the server's `Dockerfile`, the deploy steps in `deploy/` with no secrets in them, and `docs/runbook.md` (deploy, roll back, change a secret). The index is copied in from local `data/`, so the image is never pushed anywhere public. Needs P3.8, P3.10, Checkpoint 2, and P1.18 allowing an index on a server (Claude Code)
- [ ] P3.12 Write the script that registers `/find` with Discord, in `worker/scripts/`. Needs P3.9 and the owner's Discord account (Antigravity)
- [ ] P3.13 Let a friend send the saved video file, only for sites that failed P3.6. Same limits: 25 MB and 60 seconds. Discord's file host goes on the video host list of P1.17. Needs P3.6, P3.9 and P3.11 (server side: Claude Code; Worker side: Antigravity)
- [ ] P3.14 End-to-end check: one real clip answered from a phone, the deploy checklist done, and a test that request logs hold a hashed id and no link. Needs P3.9 to P3.12 and P2.9 (Antigravity)
- [ ] P3.5 **Owner:** invite 3 to 5 friends, add their Discord user ids to the allowlist in the Worker's secrets, and collect what they say. Needs P3.14

**Checkpoint 3:** the Workers AI benchmark run (P2.9) also meets the pass rule of Checkpoint 2, and friends have tried it for a week; record how many requests, how many right, and the top complaints.

## Phase 4: Fingerprints

Goal: clips with no dialogue start getting matched. This is the next stage after the bot: a listening app that matches by sound, built across Phases 4 and 5.

- [ ] P4.1 Compare Panako and ShazamKit custom catalogs on 10 no-dialogue clips in a notebook (Antigravity)
- [ ] P4.2 **Owner:** decide which engine, and which small set of titles you can legally use as reference audio
- [ ] P4.3 Write `fingerprint.py` with the chosen engine (Claude Code)
- [ ] P4.4 Try voice isolation (Demucs) and speed correction before fingerprinting; keep it only if the benchmark improves (Claude Code)
- [ ] P4.5 Update `combiner.py` to merge both engines: agreeing titles near the same timestamp raise confidence (Duet)

**Checkpoint 4:** the no-dialogue clips in the benchmark improve, and overall accuracy doesn't drop.

## Phase 5: iPhone app

Goal: share a clip straight from TikTok or Instagram on the iPhone, and let the app listen.

- [ ] P5.1 **Owner:** decide how to build for iPhone. Apple's tools (Xcode) need a Mac; the options are a borrowed or cloud Mac, or a cross-platform framework. This blocks the rest of Phase 5
- [ ] P5.2 Extend the job API of P3.8 for the app (Claude Code)
- [ ] P5.3 Share-sheet extension that sends the link to the API
- [ ] P5.4 Screen-recording broadcast extension that sends short audio chunks to the API (it has a 50 MB memory limit)
- [ ] P5.5 Microphone mode

**Checkpoint 5:** the same benchmark clips work through the app.

## Phase 6: Launch decision

- [ ] P6.1 **Owner:** get a paid subtitle license or another legal data source
- [ ] P6.2 **Owner:** settle how links are handled under TikTok's and YouTube's terms
- [ ] P6.3 **Owner:** decide on making money (streaming links, creator tools, ads)
- [ ] P6.4 Only then: a public bot, app or service (the code is already public)

## Open questions

Add questions here with a date; the orchestrator raises them with Terrell.

- 2026-12-14: How to build the iPhone app without a Mac? (P5.1)
- 2026-12-24: What do OpenSubtitles' developer terms allow: storing, indexing, naming the source, a copy on a server? (P1.18)
- 2026-12-24: How many free downloads a day does OpenSubtitles really give, 20 or 10, and when does the count reset? (P1.6)
- 2026-12-24: Do TikTok, Instagram and YouTube allow downloads from Azure? (P3.6)
- 2026-12-24: When the top two are different episodes of the same show, is the answer "found" or "not sure"? The plan only says to name both. (P1.12)
- 2026-12-24: How long does the Azure server take to wake, what's the smallest size, and does it stay awake after returning 202? Does the free grant apply to student subscriptions? (P3.6, P3.8, P3.11)
- 2026-12-24: How does the server remember used calls, to refuse a replay, when it sleeps in between? (P3.8)
- 2026-12-24: Do the Worker's build size and CPU time fit the free plan? (P3.7)
- 2026-12-24: Does the server wake within 30 seconds? Cloudflare may cut off the Worker's work 30 seconds after it has replied to Discord. If waking is slower, the Durable Object has to send the job instead (P3.6 measures it, P3.9 builds it)
- 2026-12-24: What's Discord's free upload limit, and what are its exact signature rules? (P3.9)
- 2026-12-24: Which reference audio could a listening app legally use? (P4.2)
