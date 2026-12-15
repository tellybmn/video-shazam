# ADR 0001: Match by dialogue first, add audio fingerprints later

**Status:** Accepted (records the decision in `docs/plan.md`, Dec 14, 2026)
**Date:** 2026-12-15
**Deciders:** Terrell

## Context

The app has to name the source of a short social clip. Social clips are often sped up (claims of 1.15x to 1.25x are unverified), pitch-shifted, cropped, or have music laid over them. There are two known ways to match audio to a source, and building both at once is too much for one person learning as they go.

The bigger constraint is data. Subtitles are available free in small amounts (OpenSubtitles, 20 a day with a free account). Reference audio for fingerprinting means the full audio of every movie and show, which nobody offers free and which needs licensing.

## Decision

Phase 1 matches by dialogue: transcribe the clip with faster-whisper, then fuzzy-search the text against a Meilisearch index of subtitle windows. Audio fingerprinting joins in Phase 4 as a second engine for a small set of titles, and the combiner merges both.

## Options considered

### Option A: Dialogue search first (chosen)

| Dimension | Assessment |
| --- | --- |
| Complexity | Low to medium: Whisper and Meilisearch are both off the shelf |
| Cost | Free on the laptop; hosted Whisper is about $0.26 to $0.33 per 1,000 clips |
| Scalability | Subtitle index grows 20 titles a day on the free tier; 500 titles fits easily |
| Familiarity | Python, text search: close to what Terrell knows |

**Pros:** survives speed and pitch changes because the words stay the same; data is cheap; timestamps come straight from subtitle times.
**Cons:** fails on clips with no talking or with music over the dialogue; short common lines ("Let's go") match hundreds of films; Whisper mistakes lower the match score.

### Option B: Audio fingerprints first

| Dimension | Assessment |
| --- | --- |
| Complexity | High: peak extraction, hashing, speed correction or a library like Panako |
| Cost | Reference audio needs licenses; GPU time for voice isolation |
| Scalability | Database grows with hours of reference audio, not lines of text |
| Familiarity | New: signal processing |

**Pros:** works without dialogue; very precise timestamps.
**Cons:** plain fingerprints break on speed-ups and pitch shifts; no legal free source of reference audio.

### Option C: Build both together

**Pros:** best coverage from day one.
**Cons:** doubles the work before the first result, and the benchmark can't say which engine helped.

## Trade-offs

Option A gets a working answer for the most common case (clips with talking) with free data, and the benchmark shows exactly where it fails. Option B's main strength, clips without dialogue, is worth adding only once the benchmark proves those clips are common enough to matter.

## Consequences

- **Easier:** Phase 1 is reachable in days; everything runs on the laptop; the code is pure Python with stub-friendly modules.
- **Harder:** music-only clips fail until Phase 4. The combiner's "confident" rule has to stay simple until a second engine exists.
- **Revisit:** after the first benchmark (P2.4), if no-dialogue clips are a large share of failures, move Phase 4 earlier. Revisit the search engine if Meilisearch's fuzzy matching can't handle Whisper's mistakes.

## Action items

- [ ] P1.5 to P1.13: build the dialogue pipeline
- [ ] P2.4: measure accuracy by edit tag, including `no_dialogue`
- [ ] P4.1: compare Panako and ShazamKit once the benchmark says when fingerprints are worth it
