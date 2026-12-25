# ADR 0004: Use Discord, and write the Worker in Rust

**Status:** Accepted (records the owner's decision in the plan approved Dec 24, 2026)
**Date:** 2026-12-24
**Deciders:** Terrell

## Context

ADR 0003 puts a Cloudflare Worker in front of the pipeline. Two choices were still open: which chat app friends use, and which language the Worker is written in.

This is a portfolio and learning project with no deadline. Learning Rust is one of its goals.

## Decision

- **Chat app: Discord.** Friends type `/find link:<url>`. The Worker checks Discord's signature, sends a "thinking" reply within 3 seconds, and later edits that reply with the answer.
- **Worker language: Rust**, with the `workers-rs` library, compiled to WebAssembly. There's no TypeScript fallback.

The Python pipeline stays Python. Rust is only for the code in `worker/`.

## Options considered

### Chat app

| | Discord (chosen) | Telegram |
| --- | --- | --- |
| Setup | An application, a registered command, signed requests | A bot token and a webhook |
| Fit | The owner's pick | Was the planning recommendation |
| Main catch | An answer is due within 3 seconds, so every reply is a deferred one | Not what the owner wanted to use |

### Worker language

| Dimension | Rust (chosen) | TypeScript |
| --- | --- | --- |
| Complexity | Higher: WebAssembly build, fewer examples | Lower: what most Cloudflare examples use |
| Cost | Free, if the build fits the free plan | Free |
| Familiarity | New, and learning it is the point | Would teach less of what the owner wants to learn |

## Trade-offs

Telegram and TypeScript would both have been quicker. Speed isn't the goal here, and the owner chose what they want to learn and use. To keep the cost of being wrong small, a "hello" Worker (P3.7) comes before the real one, and all the Discord code sits in one file, so another chat app could replace it.

The daily counters and open jobs live in one SQLite Durable Object, not in Workers KV. KV can show an old value for 60 seconds or more, so limits could slip. Checked in Cloudflare's docs on Dec 24, 2026: SQLite Durable Objects are on the free plan, with 100,000 requests, 5 million rows read and 100,000 rows written a day, and `workers-rs` supports them. Going over makes calls fail until 00:00 UTC, with no bill.

## Consequences

- **Easier:** Discord gives a stable user id for the allowlist and a way to edit a reply later.
- **Harder:** the repo now has two languages, two sets of tests and two sets of dependencies to keep updated. The laptop needs Rust with the WebAssembly target, and Node for Cloudflare's `wrangler` tool.
- **Harder:** the owner has to review Rust while learning it, so the Worker's code stays as plain as the Python.

### Not confirmed yet

- The size limit for a Rust build on the free plan. Two Cloudflare pages disagreed: 64 MiB and 3 MB. P3.7 measures the build.
- Whether signature checks and audio handling fit in 10 ms of CPU time. P3.7 measures it.
- Discord's signature details and its free upload limit (20 MB on one page, 10 MB on older ones). P3.9 checks both against Discord's developer docs.

## Action items

- [ ] P3.1: the owner makes the Discord application
- [ ] P3.7: the "hello" Worker and its measurements
- [ ] P3.9: the full Worker
- [ ] P3.12: register `/find`
