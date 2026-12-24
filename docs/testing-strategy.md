# Testing strategy

Written Dec 15, 2026 with the `engineering:testing-strategy` skill. The rules agents must follow are in `AGENTS.md` under "Testing rules"; this file explains the plan behind them and what each module needs.

## The pyramid for this project

```
             /  Benchmark  \        50 real clips + 10 decoys, laptop only, per engine change
            /   End to end   \      a few real links through the whole pipeline, laptop only
           /    Integration    \    real Meilisearch, real Whisper, real ffmpeg; marked network/gpu
          /   Unit and safety    \  pure Python with stubs; run everywhere, in seconds
```

- **Unit and safety tests** are most of the tests. They run in CI and in cloud agents, with no network, no GPU and no Meilisearch. They finish in under 30 seconds.
- **Integration tests** check that the stubs match reality. Mark them `@pytest.mark.network` or `@pytest.mark.gpu`; they run only on the laptop with `pytest -m "network or gpu"`.
- **End to end:** P1.14's five hand-picked clips.
- **The benchmark** (Phase 2) is the top of the pyramid and the only test of accuracy. A unit test can prove the search code is correct; only the benchmark can prove it finds the right movie.

## What each module needs

| Module | Unit tests (stubs, run in CI) | Integration (laptop) |
| --- | --- | --- |
| `link_check.py` | Already written: `tests/test_link_safety.py`, 48 cases (allowlist, https only, ports, usernames in links, IPs as hosts, private and link-local addresses, mixed DNS answers) | One real lookup of `www.tiktok.com` |
| `types.py` | Dataclasses are frozen; scores outside 0 to 1 are refused if validation is added | None |
| `config.py` | Reads each setting; missing required setting gives a clear error; defaults match `.env.example` | None |
| `srt.py` | Made-up `.srt`: line times in seconds, 3-line windows overlapping by 1, odd formatting (blank lines, `<i>` tags, Windows line endings), empty file | None |
| `opensubtitles.py` | Stops at 20 downloads a day; skips titles already downloaded; resumes; HTTP client stubbed | One real download (counts toward the daily 20) |
| `indexer.py` | Builds the right documents from windows; stub client receives them; re-import replaces, doesn't duplicate | Real Meilisearch with 2 tiny titles |
| `search.py` | Stubbed hits become `Candidate`s; scores in 0 to 1; hits close in time merge; empty transcript returns nothing | Real index: a known line finds its title |
| `downloader.py` | Calls `check_link` on the link; checks every other connection, redirects included, against the approved lists; refuses playlists and channels; refuses a clip over 60 seconds, or with no length given, before any media is downloaded; stops a download that goes over the size cap, also when the site gave no size or a wrong one; deletes the temp folder on error; `DownloadError` on failure; yt-dlp stubbed | One link Terrell picks |
| `transcriber.py` | Picks GPU or CPU; model name from config; `TranscriptionError` on failure; model stubbed | A 2-second generated tone and a short spoken sample on the GPU |
| `combiner.py` | Top 3 sorted by score; `confident` margin rule; empty input; ties | None |
| `cli.py` | Prints top 3 and timings with the pipeline stubbed | P1.14 clips |

## Safety tests come first

For any module that touches input from strangers (links, media files, bot messages), the abuse-case tests from `docs/threat-model.md` are written before the code, the way `tests/test_link_safety.py` was. They're skipped until the module exists, then they run on every pull request.

Still to write when their modules arrive:

- **Downloader:** a redirect to `169.254.169.254` is refused; a 3-hour video is refused before the download finishes; the temp folder is gone after an error.
- **Media processing:** an oversized or truncated file is refused before ffmpeg decodes it.
- **Bot (Phase 3):** a burst of 100 requests hits the rate limit; a user off the allowed list gets a refusal; a reply never echoes a link back with its tracking parameters.
- **Logs:** a test that runs the pipeline with a fake link and checks the log output doesn't contain it (`docs/logging.md`).

## Fixtures

- Tiny and made up: a 3-line `.srt` you wrote, a 2-second tone generated in the test. Never a real movie's subtitles or audio, and never a real clip link.
- Shared fixtures go in `tests/conftest.py`; files go in `tests/fixtures/`.
- Generated audio is made at test time, not committed (the pre-commit hook refuses `.wav` files anyway).

## What runs where

| Where | Command | What runs |
| --- | --- | --- |
| Every `git commit` | pre-commit hooks | ruff, file checks, gitleaks on staged changes, no data files |
| Every pull request (CI) | `uv run pytest`, `ruff check`, `ruff format --check`, all hooks, gitleaks on full history | Unit and safety tests |
| Cloud agents | `uv run pytest` | Unit and safety tests |
| Laptop | `uv run pytest -m "network or gpu"` | Integration tests |
| Laptop, after each engine change | `python benchmark/run.py` (planned) | The benchmark |

## Coverage

No percentage gate yet: with almost no code, a number would mean little. Instead:

- Every module has a test file with the same name.
- `link_check.py` and anything else that guards a security boundary is tested on every branch (each refusal reason has a test).
- A bug fix comes with a test that failed before the fix.
- Revisit at the end of Phase 1: if coverage drops below about 80% on the pure-Python modules, add `pytest-cov` and a floor.

## Gaps today

- No integration tests can run in CI, so a stub that drifts from the real library goes unnoticed until the laptop run. Keep stubs small and copy the real return shape.
- Nothing tests timing yet. The benchmark covers the 2.5 s target; unit tests shouldn't.
