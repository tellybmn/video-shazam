# Testing strategy

Written Dec 15, 2026 with the `engineering:testing-strategy` skill, and updated Dec 24, 2026 for the approved plan. The rules agents must follow are in `AGENTS.md` under "Testing rules"; this file explains the plan behind them and what each module needs.

## The pyramid for this project

```
             /  Benchmark  \        50 real clips + 10 decoys, laptop only, per engine change
            /   End to end   \      a few real links through the whole pipeline, laptop only
           /    Integration    \    real downloads, real Whisper, real ffmpeg; marked network/gpu
          /   Unit and safety    \  pure Python with stubs; run everywhere, in seconds
```

- **Unit and safety tests** are most of the tests. They run in CI and in cloud agents, with no network and no GPU. SQLite comes with Python, so search is tested for real, on a temp file. They finish in under 30 seconds.
- **Integration tests** check that the stubs match reality. Mark them `@pytest.mark.network` or `@pytest.mark.gpu`; they run only on the laptop with `pytest -m "network or gpu"`.
- **End to end:** P1.14's five hand-picked clips on the laptop, and P3.14's one real clip from a phone.
- **The benchmark** (Phase 2) is the top of the pyramid and the only test of accuracy. A unit test can prove the search code is correct; only the benchmark can prove it finds the right movie.

## What each module needs

| Module | Unit tests (stubs, run in CI) | Integration (laptop) |
| --- | --- | --- |
| `link_check.py` | Already written: `tests/test_link_safety.py`, 47 cases (allowlist, https only, ports, usernames in links, IPs as hosts, private and link-local addresses, mixed DNS answers). `tests/test_link_check.py` adds the clean link, non-ASCII characters, input that isn't text, the exact allowlist, and no leaks in logs or errors. `tests/test_link_check_random.py` checks the same rules on thousands of random links and addresses, made by Hypothesis | One real lookup of `www.tiktok.com` |
| `types.py` | Dataclasses are frozen; a score outside 0 to 1 or an unknown status is refused; season and episode empty for a movie | None |
| `config.py` | Reads each setting; missing required setting gives a clear error; defaults match `.env.example` | None |
| `srt.py` | Made-up `.srt`: line times in seconds, 3-line windows overlapping by 1, odd formatting (blank lines, `<i>` tags, Windows line endings), empty file; sound notes, speaker names, music lines and tags stripped, and a line that's only a sound note | None |
| `opensubtitles.py` | The dry run writes the manifest and downloads nothing; stops at the quota the API reports, and at 20 even if it reports more; skips files already there; resumes; finds the right episode; HTTP client stubbed | One real download (counts toward the daily limit) |
| `indexer.py` | Temp SQLite file with 2 made-up titles, one a show: fields match `AGENTS.md`; a rebuild replaces, doesn't duplicate; a failed rebuild leaves the old file; FTS5 is present | None: the unit tests use real SQLite |
| `search.py` | On a temp index: a known line finds its title and episode; misheard words still find it; scores in 0 to 1; hits within 10 seconds merge; when one title has more than 3 of the best hits, a close second title is still in the list; short query; empty transcript returns nothing; quotes, `OR`, `NEAR` and `*` in a transcript are plain words | The real 72-file index: a known line finds its title |
| `downloader.py` | Calls `check_link` on the link; checks every other connection, redirects included, against the approved lists; refuses playlists and channels; refuses a clip over 60 seconds, or with no length given, before any media is downloaded; stops a download that goes over 25 MB, also when the site gave no size or a wrong one; deletes the temp folder on error; `DownloadError` on failure; yt-dlp stubbed | One link Terrell picks |
| `transcriber.py` | Picks GPU or CPU; model name from config; voice filter on; low-confidence segments dropped; language reported; `TranscriptionError` on failure; model stubbed | A 2-second generated tone and a short spoken sample on the GPU |
| `combiner.py` | Every rule under "The three answers" in `AGENTS.md`: just above, at and below each threshold; too few words; not English; two close episodes of one show are both named (the status waits for the owner's answer); ties; empty input. The lead: 4 hits from one title above a rival 0.05 behind is `not_sure`, the same with the rival 0.15 behind is `found`; a list with only one movie in it is `found` when the score is high enough; two movies with the same name count as two titles. `top` holds at most 3, one per movie or episode, best first | None |
| `pipeline.py` | Stages stubbed: both entry points give the same shape; too little talking skips search; timings for each stage; no link in the logs | P1.14 clips |
| `cli.py` | Prints each of the three answers and the timings, with the pipeline stubbed; minutes rounded | P1.14 clips |
| `signing.py` (P3.8) | The shared vectors; a changed body, a wrong secret, an old timestamp and a repeated call are refused; signatures compared with `hmac.compare_digest` | None |
| `server.py` (P3.8) | Pipeline stubbed: 202 at once; an unsigned call starts no job; success, failure and time-out each report back once, by the deadline that came with the job; temp files gone after each | Container starts and refuses an unsigned job (P3.11) |
| `transcriber_remote.py`, `audio_pack.py` (P3.10) | Worker stubbed: same `Transcript` shape as the local one; size cap; a used-up allowance and Worker errors become `TranscriptionError` | Real ffmpeg shrinks a generated tone |
| `worker/` (P3.7, P3.9) | See "The Worker" below | One deploy with the owner watching |
| `benchmark/run.py`, `benchmark/label_helper.py`, `benchmark/workers_ai.py` | Pipeline and Workers AI stubbed: a cached transcript skips the download; the report has no links; each split is counted apart; the pass rule and allowance sums; a used-up allowance stops the run and keeps what's cached; the token never shows in the report, the logs or an error. The label helper runs on a made-up index | The benchmark itself |

## The Worker

Rust tests run with `cargo test`, and `cargo clippy` checks the code. P3.7 adds both to CI as their own job. Keep the rules (signature, allowlist, limits, message text) in plain functions that don't touch Cloudflare, so they can be tested without it.

- **Shared vectors:** Python and Rust both read `tests/fixtures/hmac_vectors.json`. The secret in it is made up. If one side changes how it signs, its own tests fail.
- **Discord's signature:** known good and bad examples; a missing header; a changed body.
- **Limits:** the 10th clip of the day passes and the 11th doesn't; a second clip while one is running is refused; the 101st overall is refused; counters start again at 00:00 UTC. Two commands from one friend at the same moment open one job, not two.
- **Job expiry**, with a clock the test controls: at 119 seconds the job is open, at 120 it's closed; the slot is free again and the friend can send another clip; the "took too long" message is sent once, also when the alarm runs twice; a late alarm doesn't block a new command.
- **Late and repeated calls:** a reply after expiry is refused, and the message stays as it was; late audio, and audio over the size cap, is refused before Workers AI is called; a second `/internal/transcribe` for one job is refused; a second reply is refused; a reply and the expiry together send one message.
- **When something is down:** a failed `POST /jobs` closes the job and frees the slot; when the Durable Object can't answer, new clips are refused, not let through.
- **Workers AI's answer:** a made-up response, `tests/fixtures/workers_ai_response.json`, becomes the right `Transcript`. The benchmark's tests read the same file.
- **Replies:** each of the three answers and each error code has a message, and none repeats the link.
- **Not covered by tests:** real Discord, real Workers AI, and CPU time. P3.7 measures and P3.14 tries them.

## Safety tests come first

For any module that touches input from strangers (links, media files, bot messages), the abuse-case tests from `docs/threat-model.md` are written before the code, the way `tests/test_link_safety.py` was. They're skipped until the module exists, then they run on every pull request.

Still to write when their modules arrive:

- **Downloader:** a redirect to `169.254.169.254` is refused; a 3-hour video is refused before any media is downloaded; a file over 25 MB is stopped, also when the site gave a wrong size; the temp folder is gone after an error.
- **Media processing:** an oversized or truncated file is refused before ffmpeg decodes it.
- **Search:** a transcript full of search operators changes nothing but the words searched for.
- **Server (Phase 3):** an unsigned, stale or replayed call is refused.
- **Worker (Phase 3):** a bad Discord signature is refused; a user off the allowed list gets a refusal; a burst of 100 requests hits the limit; an unsigned `/internal/` call is refused; a reply or audio for a job it never started, or one that's closed, is refused; a reply never repeats a link.
- **Logs:** a test that runs the pipeline with a fake link and checks the log output doesn't contain it (`docs/logging.md`). The Worker gets the same test, for links and plain user ids.

## Fixtures

- Tiny and made up: a 3-line `.srt` you wrote, a 2-second tone generated in the test. Never a real movie's subtitles or audio, never a real clip link, and never a real key or Discord user id.
- Shared fixtures go in `tests/conftest.py`; files go in `tests/fixtures/`.
- Generated audio is made at test time, not committed (the pre-commit hook refuses `.wav` files anyway).

## What runs where

| Where | Command | What runs |
| --- | --- | --- |
| Every `git commit` | pre-commit hooks | ruff, file checks, gitleaks on staged changes, no data files |
| Every pull request (CI) | `uv run pytest`, `ruff check`, `ruff format --check`, all hooks, gitleaks on full history; from P3.7 also `cargo test` and `cargo clippy` | Unit and safety tests |
| Cloud agents | `uv run pytest` | Unit and safety tests |
| Laptop | `uv run pytest -m "network or gpu"` | Integration tests |
| Laptop, after each engine change | `python benchmark/run.py` (planned) | The benchmark with faster-whisper, and once with Workers AI before friends are invited (P2.9) |

## Coverage

No percentage gate yet: with almost no code, a number would mean little. Instead:

- Every module has a test file with the same name.
- `link_check.py`, `signing.py`, the Worker's checks and anything else that guards a security boundary is tested on every branch (each refusal reason has a test).
- A bug fix comes with a test that failed before the fix.
- Revisit at the end of Phase 1: if coverage drops below about 80% on the pure-Python modules, add `pytest-cov` and a floor.

## Gaps today

- No integration tests can run in CI, so a stub that drifts from the real library goes unnoticed until the laptop run. Keep stubs small and copy the real return shape.
- Nothing tests timing yet. The benchmark reports the time per stage, and P3.14 checks the 30 second target; unit tests shouldn't.
- The thresholds of the three answers are guesses until P2.3. The unit tests prove the rules are followed, not that the numbers are good.
- The benchmark's score rests on about 25 clips, so each one moves it about 4 points. Treat small changes as noise.
- Nothing tests whether a site still allows downloads from Azure after P3.6. The first sign will be `download_failed` in the logs.
