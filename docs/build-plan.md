# Build plan: Video Shazam

This is the step-by-step plan the agents build from and the orchestrator channel tracks. `docs/plan.md` explains why; this file says what to do, in what order, and who does it.

## How to use this file

- Every step has an id (`P1.3`), an owner, and a checkbox.
- The agent that finishes a step ticks its box **in the same pull request** as the work, and adds the PR number after it: `- [x] P1.3 ... (#12)`.
- A step marked **Owner** is done by Terrell, not an agent. The orchestrator reminds him of these.
- A phase's **Checkpoint** must pass before the next phase starts. The orchestrator records the date and result under the checkpoint.
- Don't renumber steps. To add one, give it the next free number in its phase. To drop one, strike it through (`~~P2.4 ...~~`) and say why.

## Who does what

| Agent | Where it runs | Best for | Can't do |
| --- | --- | --- | --- |
| **Claude Code** | The laptop (bmn), with the RTX 4050, ffmpeg and a local Meilisearch | Anything that needs the GPU, real downloads, the Meilisearch server or real clips: transcription, indexing, benchmark runs, end-to-end tests | Nothing major; it's the main builder |
| **Claude Duet** | Cloud threads, started from the phone | Pure Python with no GPU or network: data types, parsing, search logic against stubs, the combiner, tests, docs, reviewing PRs | GPU work, real downloads, running Meilisearch |
| **Antigravity** | The IDE on the laptop | Hands-on sessions with Terrell watching: notebooks, debugging, the bot, anything visual or in a browser, a second-opinion review | Nothing major; keep it off modules another agent has open |
| **Owner (Terrell)** | Anywhere | Accounts and keys, picking titles and clips, labeling the benchmark, merging PRs, legal and terms decisions | |

Default rule: if a step needs the GPU, real data or a running server, it's Claude Code's. If it's pure logic plus tests, Duet can take it. Two agents never work on the same module at the same time. On the laptop each agent works in its own git worktree, one per step, as `AGENTS.md` describes under "One worktree per agent on the laptop".

## Phase 0: Setup

Goal: every agent can open the repo, read the rules and run the (empty) tests.

- [x] P0.1 Create the private repo with README and plan (Claude Duet)
- [x] P0.2 Write `AGENTS.md`, `CLAUDE.md` and this build plan (Claude Duet)
- [ ] P0.3 **Owner:** connect the repo in Antigravity and in Claude Code on the laptop, and check both see `AGENTS.md`
- [x] P0.4 Add `pyproject.toml` with project metadata, `pytest` and `ruff` config, and `[dev]` extras; add `tests/test_smoke.py` that imports the package (Duet) (#3)
- [x] P0.5 Add a GitHub Actions workflow that runs `ruff check` and `pytest` (default tests only) on every PR (Duet) (#3)
- [x] P0.6 Add `.env.example` with the OpenSubtitles, Meilisearch and Whisper settings (Claude Duet)
- [ ] P0.7 **Owner:** install Python 3.11+, ffmpeg and Meilisearch on the laptop; Claude Code checks each runs and records versions in `README.md` (Claude Code)
- [x] P0.8 Add the Antigravity hand-off skill in `.claude/skills/handoff-to-antigravity` (Claude Duet)
- [x] P0.9 Prepare the repo to go public: rules for text from strangers, keep `benchmark/clips.csv` local, threat model and dev-process docs, PR template, `SECURITY.md`, Dependabot config (Claude Duet)
- [ ] P0.10 **Owner:** make the repo public, then in Settings: a ruleset on `main` (require a pull request and the CI check, block force pushes, no bypass), secret scanning with push protection, Dependabot alerts, CodeQL default setup, private vulnerability reporting, and approval for workflows from all outside contributors. The two CI checks to require are **Lint and tests** and **Secrets and repo hygiene**; they appear in the ruleset's list after CI has run once
- [x] P0.11 Add pre-commit hooks (ruff, gitleaks, no data files), the uv lockfile, the link-check safety tests, the design, testing, logging and ADR docs, and the skills map in `AGENTS.md` (Claude Duet) (#3)

**Checkpoint 0:** a fresh clone on the laptop passes `pytest` and `ruff check`, and CI passes on a PR.

## Phase 1: Laptop script

Goal: `python -m video_shazam.cli "<link>"` prints the right title and timestamp for a hand-picked clip.

- [ ] P1.1 Write `types.py`: `AudioClip`, `Transcript`, `Candidate`, `Result`, plus `DownloadError` and `TranscriptionError` (Duet)
- [ ] P1.2 Write `config.py` that reads settings from `.env` (Duet)
- [ ] P1.3 **Owner:** make a free OpenSubtitles account and API key; put them in `.env` on the laptop
- [ ] P1.4 **Owner:** pick the first 50 titles (movies and shows with lots of memorable dialogue) and list them in `data/titles.csv` with title, year and IMDb id. This file is committed; subtitles are not
- [ ] P1.5 Write `srt.py`: parse an `.srt` file into lines with start and end seconds, and group them into 3-line windows overlapping by 1 line. Test with a made-up `.srt` (Duet)
- [ ] P1.6 Write `opensubtitles.py`: download English subtitles for each title in `titles.csv`, stop at 20 a day, skip titles already downloaded, resume the next day (Claude Code)
- [ ] P1.7 Run P1.6 daily until all 50 subtitle files are in `data/subtitles/` (Owner starts it, about 3 days)
- [ ] P1.8 Write `indexer.py`: load windows from P1.5 into Meilisearch with the index shape in `AGENTS.md`. Unit tests use a stub client (Duet); a `network` test against the real server (Claude Code)
- [ ] P1.9 Write `search.py`: query the index with the transcript, return top 3 `Candidate`, score normalized 0 to 1. Unit tests use a stub (Duet)
- [ ] P1.16 Tighten `link_check.py` before P1.10 uses it, from the separate review on Dec 24, 2026. Return a clean link built from the checked host, path and query, with no port or `#` part. Refuse any link with a non-ASCII character. Raise `UnsafeLinkError` for input that isn't text. Say in `check_link`'s docstring that the caller must check every redirect and connect only to `addresses`. Add tests for: an unlisted subdomain, a trailing dot, a NUL character, a private address listed before a public one, the returned `url` and `addresses`, no link in the logs, no leaks from port, invalid-IP or DNS errors, and the exact contents of `ALLOWED_HOSTS`. Update the `link_check.py` row in `AGENTS.md` if the contract changes (Duet)
  - `m.tiktok.com` links stay refused, as the owner decided on Dec 24, 2026. Don't add it to `ALLOWED_HOSTS`, and add a test that it's refused
- [ ] P1.17 Give the video files' hosts their own short list in `link_check.py`, as the owner decided on Dec 24, 2026. The sites serve the files from other hosts (such as `*.googlevideo.com`, `*.tiktokcdn.com` and `*.cdninstagram.com`), so add a separate check for those with every check `check_link` makes, and only letters, digits, hyphens and dots in the host. A link someone shares still only gets `ALLOWED_HOSTS`. Entries that cover subdomains match on a dot boundary: the host ends with `.googlevideo.com`. Add tests for: a real subdomain, `evilgooglevideo.com`, `googlevideo.com.evil.example`, a private address behind an allowed host, and a video host refused as a shared link. Confirm the hosts with one real download per site on the laptop: ask the owner for one link per site and for yt-dlp as a new dependency first. Note every host yt-dlp contacts. If it needs one that's on neither list, such as a site's own API host, don't add it to either: name it in the pull request and ask the owner about a third list, for API hosts, with the same checks. The repo is public, so write down only endings such as `.googlevideo.com`, never full hostnames or links (Claude Code)
- [ ] P1.10 Write `downloader.py`: yt-dlp plus ffmpeg to a 16 kHz mono WAV in a temp folder, with `DownloadError` on failure. Needs P1.16 and P1.17. Call `check_link` on the shared link. Take one video only, and refuse playlists and channels. Clips can be 60 seconds at most, as the owner decided on Dec 24, 2026: read the length from yt-dlp's metadata and refuse a longer clip, or one with no length, before any media is downloaded. Cap the size too, and stop the download as soon as it goes over, because a site can leave the size out or get it wrong (50 MB is a suggestion, for the owner to confirm). Check the real length again after decoding. Turn off yt-dlp's generic extractor, put a time limit on the DNS lookup, and never log a `CheckedLink` (Claude Code)
  - **Every connection has to be checked, not only the first link.** An allowed link can lead elsewhere: `youtube.com/redirect?q=...` passes `check_link`. yt-dlp also follows redirects and looks up addresses by itself. One way to hold it to the checked addresses is a small proxy on `127.0.0.1`, set as yt-dlp's `proxy`, that answers only `CONNECT` on port 443, checks each host against the approved lists in `link_check.py` and connects only to an address that passed. Give ffmpeg only files that are already downloaded. Test that a redirect to a host off the lists, and a host that resolves to a private address, are both refused
- [ ] P1.11 Write `transcriber.py`: faster-whisper on GPU when available, CPU otherwise; model name from config (Claude Code)
- [ ] P1.12 Write `combiner.py`: for now, pass dialogue candidates through and set `confident` when the top score beats the second by a set margin (Duet)
- [ ] P1.13 Write `cli.py` that runs the whole pipeline and prints the top 3 with timing for each stage (Claude Code)
- [x] P1.15 Write `link_check.py` so `tests/test_link_safety.py` passes unchanged: https only, allowlisted hosts, refuse private and link-local addresses. Do it before P1.10, which must call it on every redirect (Duet) (#8)
- [ ] P1.14 **Owner:** find 5 clips from indexed titles and try them with Claude Code; note which worked in the PR

**Checkpoint 1:** at least 3 of the 5 hand-picked clips return the right title in the top 3. Record the result and the timings here.

## Phase 2: Benchmark

Goal: a number for accuracy, speed and cost, and a list of what fails.

- [ ] P2.1 **Owner:** find 50 clips from indexed titles with a mix of edits (plain, sped up, pitched, music over dialogue, no dialogue) and 10 decoys from titles not in the index; fill `benchmark/clips.csv` on the laptop (never committed; columns in `benchmark/clips.example.csv`)
- [ ] P2.2 Write `benchmark/run.py`: run every clip through the pipeline and write a dated report to `benchmark/results/` with the metrics in `AGENTS.md` (Claude Code)
- [ ] P2.3 Add a "not found" rule: if the top score is under a threshold, answer not found. Tune it on half of the clips and report on the other half (Claude Code)
- [ ] P2.4 Run the first benchmark and write a short summary of failures by edit tag (Claude Code)
- [ ] P2.5 Grow the index toward 500 titles at 20 subtitle files a day (Owner starts it; about 23 days)
- [ ] P2.6 Try one improvement at a time, each with a benchmark run: a larger Whisper model, a bigger subtitle window, re-ranking the top 10 with fuzzy matching (Claude Code; Antigravity for notebook experiments)
- [ ] P2.7 Add cost per 1,000 clips to the report, from measured times on the laptop and the hosted Whisper prices in `docs/plan.md` (Duet)

**Checkpoint 2:** a benchmark report exists with at least 70% top-1 accuracy on clips with dialogue, and decoys mostly answered "not found". If it's below that, Phase 3 waits and P2.6 continues.

## Phase 3: Bot

Goal: Terrell and a few friends can share a link from their phones and get an answer.

- [ ] P3.1 **Owner:** pick Discord or Telegram, and make the bot account and token
- [ ] P3.2 Write `bot.py`: receive a link, run the pipeline, reply with the top 3 and timings; one request at a time; runs on the laptop (Antigravity)
- [ ] P3.3 Add basic limits: allowed users only, one clip of 60 seconds at most, a friendly error for unsupported links (Antigravity)
- [ ] P3.4 Log each request's timing and result (no audio, no user data beyond an id) so the benchmark can learn from real use (Claude Code)
- [ ] P3.5 **Owner:** invite 3 to 5 friends and collect what they say

**Checkpoint 3:** friends have tried it for a week; record how many requests, how many right, and the top complaints.

## Phase 4: Fingerprints

Goal: clips with no dialogue start getting matched.

- [ ] P4.1 Compare Panako and ShazamKit custom catalogs on 10 no-dialogue clips in a notebook (Antigravity)
- [ ] P4.2 **Owner:** decide which engine, and which small set of titles you can legally use as reference audio
- [ ] P4.3 Write `fingerprint.py` with the chosen engine (Claude Code)
- [ ] P4.4 Try voice isolation (Demucs) and speed correction before fingerprinting; keep it only if the benchmark improves (Claude Code)
- [ ] P4.5 Update `combiner.py` to merge both engines: agreeing titles near the same timestamp raise confidence (Duet)

**Checkpoint 4:** the no-dialogue clips in the benchmark improve, and overall accuracy doesn't drop.

## Phase 5: iPhone app

Goal: share a clip straight from TikTok or Instagram on the iPhone.

- [ ] P5.1 **Owner:** decide how to build for iPhone. Apple's tools (Xcode) need a Mac; the options are a borrowed or cloud Mac, or a cross-platform framework. This blocks the rest of Phase 5
- [ ] P5.2 Move the pipeline behind a small web API on a server (Claude Code)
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

- 2026-12-14: Which 50 titles go in first? (P1.4)
- 2026-12-14: Discord or Telegram for the bot? (P3.1)
- 2026-12-14: How to build the iPhone app without a Mac? (P5.1)
