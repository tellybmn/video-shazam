# Logging

How modules log, and what they must never log. Short on purpose: the rules matter more than the setup.

## How

- Each module gets its own logger at the top: `logger = logging.getLogger(__name__)`.
- Modules never call `print` or `logging.basicConfig`. Only `cli.py` (and later `server.py`) sets up logging, once, at startup. The Worker is Rust and logs through Cloudflare, under the same rules.
- Levels:
  - `DEBUG`: details useful while building (number of windows indexed, which device Whisper picked).
  - `INFO`: one line per stage per job, with its time: `job=3f2a stage=transcribe took_s=0.81`.
  - `WARNING`: something odd that didn't stop the job (a retry, a slow stage).
  - `ERROR`: the job failed. Log it once, where it's handled, with `logger.exception(...)` to keep the traceback.
- Format: `time level module message`, with `key=value` pairs in the message so logs can be searched.

## Every job gets an id

The pipeline makes a short random job id when a link arrives and puts it on every log line for that job. The id is how you follow one request through the logs, instead of the link.

## Never log

These come from the threat model ("Information disclosure" and "Repudiation"):

- **Links.** A link says what someone was watching. Log the platform (`tiktok`, `youtube`, `instagram`) and the job id instead.
- **Usernames, chat ids or names.** Only the Worker sees user ids. It logs a hashed one: `sha256(salt + user_id)`, with the salt in the Worker's secrets, so the same user gets the same hash but it can't be reversed by guessing.
- **API keys, tokens, `.env` values.** Not even partly.
- **Transcripts.** They can contain what people in the clip said. Log the transcript length and language.
- **Full exception messages from yt-dlp or HTTP clients without reading them first.** They often contain the URL. Catch, then log a clean message.

## Keeping logs

- Phase 1 and 2: logs go to the terminal (stderr). Nothing is kept.
- Phase 3: the Worker's logs stay with Cloudflare and the server's with Azure, for 14 days at most. P3.4 checks what each host keeps, and that neither adds links or user ids of its own.
- Benchmark reports are not logs: they hold titles and numbers only and are committed (see `AGENTS.md`, Benchmark rules).

## Testing it

When the pipeline exists, a test runs it with stubbed stages and a fake link, captures the logs with pytest's `caplog`, and checks the link doesn't appear (`docs/testing-strategy.md`).
