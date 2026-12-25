# ADR 0002: Search subtitles with SQLite and a fuzzy re-rank

**Status:** Accepted (records the owner's decision in the plan approved Dec 24, 2026)
**Date:** 2026-12-24
**Deciders:** Terrell

This replaces the search engine named in [ADR 0001](0001-dialogue-first-matching.md), which was Meilisearch. The rest of ADR 0001 stands: dialogue first, fingerprints later.

## Context

The first library is 48 movies plus season 1 of Suits and season 1 of Shameless (US), about 72 subtitle files. That's roughly 45,000 windows of 3 subtitle lines, which is a small amount of text.

The same search has to run in two places: on the laptop, for building and benchmarking, and on a small hosted server that friends use (ADR 0003). If the two used different engines, the benchmark wouldn't say anything about what friends get. The budget is $0, and the hosted server sleeps when nobody uses it, so a second server process next to it is a real cost.

Speech to text makes mistakes, so the search has to cope with misheard words.

## Decision

Search in two stages, inside the Python process:

1. **Shortlist:** SQLite's built-in full-text search (FTS5) picks about 50 windows that share words with the transcript.
2. **Re-rank:** the `rapidfuzz` library compares the transcript with each of those windows and gives a score from 0 to 1.

The index is one file, `data/index.sqlite`, built on the laptop. The laptop and the server use the same file and the same code.

## Options considered

### Option A: SQLite FTS5 plus rapidfuzz (chosen)

| Dimension | Assessment |
| --- | --- |
| Complexity | Low: SQLite comes with Python, one new dependency |
| Cost | Free, and no extra server |
| Scalability | Plenty for 72 files; not measured beyond that |
| Familiarity | SQL and plain Python |

**Pros:** one file to copy to the server; tests use a temporary file instead of a stub; the score is ours, so its thresholds can be tuned.
**Cons:** FTS5 has no typo tolerance, so a window that shares no exact word with the transcript never reaches the re-rank; the scoring is our code to get right.

### Option B: Meilisearch

| Dimension | Assessment |
| --- | --- |
| Complexity | Medium: a separate server to install, start and secure |
| Cost | Free to self-host, but it needs memory on the hosted server |
| Scalability | Better for a much larger library |
| Familiarity | New, with a simple API |

**Pros:** typo tolerance and a ranking score out of the box.
**Cons:** a second process and an admin key, on a server that's meant to be small and to sleep. Its memory needs were not confirmed, so ruling it out for a small server is a judgment, not a measurement.

### Option C: rapidfuzz over every window, no index

**Pros:** the least code, and no shortlist that can miss.
**Cons:** compares against all 45,000 windows for every clip, and gets slower with each title added.

## Trade-offs

Typo tolerance is what Meilisearch does better. The re-rank gives most of it back, because a misheard sentence usually still has several right words, and those are enough to reach the shortlist. In return there's nothing to run, nothing to secure, and one engine for the benchmark and for friends.

## Consequences

- **Easier:** no server to install; search tests run in CI; the hosted server needs one file.
- **Harder:** clips where nearly every word is misheard. The benchmark's `music` and `speedup` tags will show how often that happens.
- **Watch for:** FTS5 has its own query language. Transcript words come from strangers' clips, so they're always passed as plain quoted words, never as a query.
- **Unconfirmed:** that CI's Python has FTS5 built in. P1.8 checks it.
- **Revisit:** if the benchmark shows the shortlist missing the right window. Meilisearch is then one possible experiment under P2.6.

## Action items

- [ ] P1.8: build `data/index.sqlite`
- [ ] P1.9: shortlist, re-rank and merge
- [ ] P2.3: tune the score thresholds
