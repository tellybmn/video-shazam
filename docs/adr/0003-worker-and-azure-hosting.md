# ADR 0003: Host it as a Cloudflare Worker in front of an Azure server

**Status:** Accepted (records the owner's decision in the plan approved Dec 24, 2026)
**Date:** 2026-12-24
**Deciders:** Terrell

## Context

A few friends should be able to send a clip from their phones, also when the laptop is off. The budget is $0 with no card on file.

Two jobs pull in different directions. Answering the chat app has to be fast and always on. Downloading and converting a clip is slow, needs ffmpeg, and is the riskiest thing the project does, because it opens links and media files that other people choose (`docs/threat-model.md`).

## Decision

Split the two jobs:

- **A Cloudflare Worker is the front door.** It talks to the chat app, checks who's allowed, counts the limits, runs speech to text on Workers AI and sends the replies.
- **An Azure server does the heavy work.** It runs on Azure Container Apps under Azure for Students, and sleeps when idle (minimum replicas 0). It downloads, converts and searches, and apart from fetching the clip it talks only to the Worker. Its image sits in a private Azure Container Registry.

They call each other like this:

| Call | From, to | What it does |
| --- | --- | --- |
| `POST /jobs` | Worker to server | Wakes the server and hands it a clip. Returns 202 at once |
| `/internal/transcribe` | Server to Worker | Sends small audio, gets a transcript back |
| `/internal/reply` | Server to Worker | Reports the answer, or the failure |

Every call, both ways, is signed with one shared HMAC secret plus a timestamp. A job may take 90 seconds, and the server always reports success or failure. If it can't, the Worker closes the job after 120 seconds and tells the friend.

## Options considered

### Option A: Worker plus Azure Container Apps (chosen)

| Dimension | Assessment |
| --- | --- |
| Complexity | High: two services, two languages, signed calls |
| Cost | $0 within the free allowances |
| Scalability | Fine for a few friends; the free allowances are the ceiling |
| Familiarity | New: Workers, containers, Azure |

**Pros:** no request waits on a long job; chat keys and AI access stay off the machine that opens untrusted media; student credit gets disabled instead of billed; no operating system to patch.
**Cons:** the first clip after a quiet spell waits for the server to wake; Azure is a data center network, so sites may block its downloads.

### Option B: Everything on the laptop

**Pros:** free, has a GPU, and home internet is less likely to be blocked.
**Cons:** only works while the laptop is on, and strangers' media gets opened on a personal computer.

### Option C: Everything on one server

**Pros:** one service, one language.
**Cons:** chat keys and AI access sit on the machine that opens untrusted media, and that machine has to be awake to answer the chat app in time.

## Trade-offs

The split costs more moving parts. It buys the thing the threat model cares about most: if a bad file takes over the server, there are no chat keys or accounts to steal there, only the shared secret. That secret still matters. Someone who has it can use up the speech-to-text allowance and send false answers, so it has to be easy to change.

## Consequences

- **Easier:** friends can use it any time; each half can be tested without the other.
- **Harder:** the signing has to match exactly in Python and Rust. Both sides run the same test vectors, `tests/fixtures/hmac_vectors.json`.
- **Speed:** the hosted target is under 30 seconds, measured. It replaces the 2.5 second goal, because a sleeping server has to wake first.
- **Order:** the laptop pipeline and the benchmark come first. The Azure download test (P3.6) runs right away, because it could sink this design cheaply.
- **If a site blocks Azure:** a friend sends the saved video file instead, then downloads run on the laptop when it's on. Never account cookies or paid proxies.
- **If OpenSubtitles' terms don't allow an index on a server** (P1.18), the hosted phase stops until there's a new plan.

### Not confirmed yet

- Whether TikTok, Instagram and YouTube allow downloads from Azure (P3.6).
- How long the server takes to wake, the smallest size allowed, the request timeout, and prices past the free grant.
- That the monthly free grant applies to student subscriptions. That's inferred from the student page listing the service.
- Whether the server wakes within the 30 seconds that Cloudflare gives the Worker after it has replied to Discord (P3.6). If not, the Durable Object sends the job (P3.9).
- That the server stays awake after it has returned 202, until the job is done (P3.8, P3.11).
- Region and quota limits on Azure for Students.
- Whether the Worker handles the audio within the free plan's 10 ms of CPU time (P3.7).

Allowances as read on Dec 24, 2026, which can change: Azure for Students gives $100 for 12 months with no card; Container Apps gives 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests a month; Workers AI gives 10,000 neurons a day, about 214 minutes of audio on Whisper turbo.

## Action items

- [ ] P3.6: test downloads from Azure
- [ ] P3.8: signing and the job API
- [ ] P3.9 to P3.14: the Worker, the server image and the end-to-end check
