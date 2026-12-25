# Architecture decision records

An ADR is a short note that records one design decision: what we chose, what else we looked at, and what it costs us. When someone (or some agent) later asks "why is it built this way?", the answer is here instead of in a chat that's gone.

## When to write one

- Picking between technologies (a search engine, Panako or ShazamKit, a chat app).
- Changing a module contract in `types.py` or the web API in `docs/system-design.md`.
- Adding a framework, a database, a queue or a hosted service.
- Anything you'd have to explain twice.

Write them with the `engineering:architecture` skill. Antigravity can copy the template below by hand.

## Rules

- File name: `NNNN-short-title.md`, numbered in order. Never reuse a number.
- Status is one of Proposed, Accepted, Superseded by NNNN, or Deprecated. Terrell decides; an agent opens it as Proposed.
- Don't rewrite an accepted ADR. To change a decision, write a new one and mark the old one Superseded.
- Add it to the list below in the same pull request.

## List

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-dialogue-first-matching.md) | Match by dialogue first, add audio fingerprints later | Accepted; its search engine is replaced by 0002 |
| [0002](0002-sqlite-search.md) | Search subtitles with SQLite and a fuzzy re-rank | Accepted |
| [0003](0003-worker-and-azure-hosting.md) | Host it as a Cloudflare Worker in front of an Azure server | Accepted |
| [0004](0004-discord-and-rust-worker.md) | Use Discord, and write the Worker in Rust | Accepted |

## Template

```markdown
# ADR NNNN: Title

**Status:** Proposed
**Date:** YYYY-MM-DD
**Deciders:** Terrell

## Context
What's the situation, and what forces are at play?

## Decision
What we're doing.

## Options considered
One short section per option, with a table: complexity, cost, how well it scales, how familiar it is. Pros and cons.

## Trade-offs
Why this option beats the others here.

## Consequences
What gets easier, what gets harder, and what to revisit.

## Action items
- [ ] Steps, with build-plan ids where they exist.
```
