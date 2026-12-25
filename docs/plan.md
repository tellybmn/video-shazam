# Video Shazam plan

Planned Dec 14, 2026. The editable copy of this plan is a Claude Doc; this file is a snapshot.

## Goal and who it's for

The app tells you which movie, TV show or YouTube video a short social clip came from, and roughly where in it. You share a TikTok, Reel or Short, and it answers with the title and a timestamp.

- **Who uses it:** people who see a clip on social media and want the full thing, plus editors and creators who need to find a clip's original source.
- **What counts as a win:** the right title in the top result, fast enough to feel instant (Gemini's target was under 2.5 seconds, which is a goal to test, not a given).
- **First version:** a link goes in, a title and timestamp come out. No phone app yet.

## How matching works

Two engines look at the same clip, and the app trusts whichever is more confident, or both when they agree. Dialogue search comes first because it survives the edits social clips go through.

1. **Dialogue search:** turn the clip's speech into text with Whisper, then fuzzy-search that text against an index of subtitles and transcripts. The best-matching subtitle line gives the title and the timestamp. Speed-ups and pitch shifts barely change the words, so this holds up well. It fails on clips with no talking, music-only edits, or lines that appear in many films.
2. **Audio fingerprint:** turn the audio into a map of loud frequency peaks and their timing, then look for the same pattern in a database of reference audio. This is how Shazam works. It handles clips with no dialogue, but plain fingerprints break when a clip is sped up or pitch-shifted. Systems like [Panako](https://github.com/JorenSix/Panako) are built to survive speed and pitch changes (its own test uses speed-ups between 93% and 107%), and Gemini's idea of isolating voices with Demucs and undoing the speed change first is worth testing.
3. **Combining them:** each engine returns a few candidates with scores. If both name the same title near the same timestamp, that's a confident answer. If they disagree, show the top two.

The fingerprint engine needs reference audio for every title, which is a much bigger and harder-to-license dataset than subtitles. That's the main reason to start with dialogue.

## Three ways to send a clip

All three routes feed the same matching engine, so they get built in order of how easy they are to test.

| Order | Route | How it gets the audio | Main limit |
| --- | --- | --- | --- |
| 1 | Share a link | A server downloads the clip from its link and pulls the audio out | Depends on downloading from TikTok and YouTube, which their terms restrict (see Data sources) |
| 2 | Screen recording | An iPhone broadcast extension (ReplayKit) receives the audio and video of whatever is playing, even in another app | The extension has a hard memory limit, reported as 50 MB on [Apple's developer forums](https://developer.apple.com/forums/thread/651367), so it should send short chunks to the server rather than process them on the phone |
| 3 | Microphone | The app listens to a TV or another phone, like Shazam does | Room noise and echo make both engines less accurate |

- **iPhone limits:** a regular third-party app can only hear the microphone. It can't tap the sound of other apps, which is why the screen recording route exists. The person has to start the recording from the system prompt each time.
- **ShazamKit:** Apple's [ShazamKit](https://developer.apple.com/shazamkit) lets an app build a custom catalog of audio signatures from your own audio and match against it, on Apple platforms and on Android. It could replace a homemade fingerprint engine for routes 2 and 3, but it still needs the reference audio, and it isn't clear how well it handles sped-up clips.

## Link prototype architecture

In phase 1 the whole pipeline runs on your laptop (bmn) as one Python script. Nothing needs a server until friends start using it.

```mermaid
flowchart LR
    link["Shared link<br/>TikTok, Reel or Short"] --> dl["Download audio<br/>yt-dlp and ffmpeg"]
    dl --> stt["Speech to text<br/>faster-whisper"]
    stt --> search["Subtitle search<br/>Meilisearch index"]
    subs["Subtitle files<br/>OpenSubtitles API"] --> search
    dl -. phase 4 .-> fp["Audio fingerprint<br/>Panako"]
    search --> combine["Combine scores<br/>top 3 with confidence"]
    fp -.-> combine
    combine --> answer["Answer<br/>title and timestamp"]
```

A link goes in, the audio is pulled out and transcribed, and the text is searched against the subtitle index to name the title and timestamp. The dashed path is the fingerprint engine, added in phase 4.

- **On the laptop:** download, speech-to-text on the RTX 4050, and the Meilisearch index. Colab on the laptop is handy for trying models.
- **On a server later:** the bot or web page that receives links. A Cloudflare Worker could take the link and pass it on, with speech-to-text on Workers AI or Groq if the laptop isn't always on.
- **Code layout:** each box is its own module (downloader, transcriber, search, fingerprint, combiner), so any one can be swapped without touching the rest.

## Data sources, terms and limits

The data is the hardest part of this project, more than the code. Every source below is fine for a private learning prototype, and every one needs a license or permission before a public launch.

| Source | What it gives | Limits found | Terms to check |
| --- | --- | --- | --- |
| [OpenSubtitles API](https://opensubtitles.tawk.help/article/about-the-api) | Subtitle files for movies and TV | 5 downloads a day with no account, 20 a day with a free account; paid "professional" plans for commercial apps, prices not listed | Building a 500-film index at 20 a day takes about 25 days. Their terms on storing subtitles in your own index aren't stated on that page |
| YouTube captions | Transcripts for creator videos | The official [captions.download](https://developers.google.com/youtube/v3/docs/captions/download) method needs permission to edit that video's captions, so it only works on your own videos | Unofficial transcript scrapers break YouTube's [Terms of Service](https://www.youtube.com/terms), which ban automated access and downloading without permission |
| yt-dlp downloads of TikTok, Reels and Shorts | The clip's audio for route 1 | Works for many sites but breaks when platforms change | YouTube's terms ban downloading without permission, and the [API policies](https://developers.google.com/youtube/terms/developer-policies) ban storing copies or separating audio. I couldn't open TikTok's terms page to confirm its wording |
| Reference audio for fingerprints | Audio of the full movies and shows | None of these sources provide it | Needs content licenses, or your own legally owned copies for private testing only |

For the private prototype, the safe path is: a free OpenSubtitles account, a small index built slowly, and clips you download one at a time for testing, never stored or shared. For a public app, plan on a paid subtitle license and an approach to links that the platforms allow.

## Benchmark plan

The benchmark is a list of 50 real social clips with the right answer for each, run through the engine every time it changes. Without it, there's no way to tell whether a change helped.

1. **Pick the titles first:** choose 50 movies and shows, and make sure each one's subtitles are in the index. A clip whose source isn't indexed can't be matched, so it tests nothing.
2. **Find clips:** for each title, find one or two TikToks, Reels or Shorts that use it. Aim for a mix: plain clips, sped-up clips, clips with music laid over the dialogue, and a few with no dialogue at all.
3. **Label them:** a spreadsheet in the repo with the link, the true title, the true timestamp, and tags for the edit type (speed-up, pitch, music, no dialogue).
4. **Add 10 decoys:** clips from titles that aren't in the index. The right answer for these is "not found", which checks that the app doesn't guess confidently.
5. **Measure:** top-1 and top-3 accuracy, accuracy by edit type, time from link to answer (split into download, speech-to-text and search), and cost per clip.

A first target: 70% top-1 accuracy on clips with dialogue, and the decoys correctly answered "not found". That number is my suggestion for a starting bar, not a known benchmark.

## Cost estimate

Speech-to-text looks cheap: about 25 to 35 cents per 1,000 clips at today's hosted prices. That's far less than Gemini's notes suggested, so the real costs will come from elsewhere.

| Piece | Price found | Per 1,000 clips of 30 seconds |
| --- | --- | --- |
| Whisper on [Groq](https://console.groq.com/docs/model/whisper-large-v3-turbo) | $0.04 per hour of audio | about $0.33 |
| Whisper on [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/models/whisper-large-v3-turbo) | $0.000513 per audio minute | about $0.26 |
| Whisper on your laptop's RTX 4050 | electricity only | near zero, but only while the laptop is on |

What still needs measuring in the benchmark:

- **Voice isolation and fingerprinting:** Demucs and fingerprint matching run on a GPU and are much heavier than speech-to-text. Time them per clip on the laptop first.
- **The search server:** Meilisearch has a free, MIT-licensed [community edition](https://github.com/meilisearch/meilisearch) you can host yourself, so the cost is the server it runs on.
- **Downloads and bandwidth:** pulling each clip from its link.
- **Data licenses:** likely the biggest cost for a public app (see Data sources).

The benchmark script should print cost per 1,000 clips from the measured times, so this table gets replaced with real numbers.

## Making money

None of this matters until the engine works, so it stays a list of ideas to test later. These come from Gemini's notes.

- **Streaming links:** "Watch it on Netflix" style links after a match, paid through affiliate programs. Which streaming services run affiliate programs is still to check.
- **Creator and editor tools:** a paid tier that finds a clip's original source for people who repost or edit clips and need to credit or license them. This may be the stronger business, because those users come back often.
- **Light ads:** possible, but ads on a tool people open for 10 seconds earn little.

Gemini also said a subscription would hold people poorly, since most users need the app only now and then. That sounds right but isn't something I could check.

## Risks

| Risk | Why it matters | What to do |
| --- | --- | --- |
| Platform terms | YouTube's terms ban downloading and automated access without permission, and TikTok's likely do too | Keep the link route private while learning. Before launch, ask a lawyer or look for an approved route |
| Subtitle copyright | Subtitles are copies of a film's script, and OpenSubtitles limits free use | Use a paid license for anything public |
| Reference audio | Fingerprinting needs audio of the full titles, which nobody offers free | Start with dialogue only. Add fingerprints for a small set you can legally use |
| Common lines | Short or generic lines ("Let's go") appear in hundreds of films | Show top-3 results and a confidence score. Use the fingerprint engine as a tiebreak later |
| Downloader breakage | yt-dlp stops working on a site whenever that site changes | Keep the downloader behind one function so it can be swapped |
| Scope | A phone app, two engines and a big index is a lot for one person | Build in the phases below and stop at each checkpoint |

## Milestones and first steps

Each phase ends with a checkpoint, and the next phase starts only once it passes.

1. **Phase 1, script on the laptop:** a Python script takes a link, downloads the audio, transcribes it with faster-whisper, and searches a Meilisearch index of 50 subtitle files. Checkpoint: it names the right title for a clip you pick by hand.
2. **Phase 2, benchmark:** build the 50-clip labeled list, grow the index toward 500 titles, and run the benchmark. Checkpoint: accuracy and time per clip are written down, and the weak edit types are known.
3. **Phase 3, bot:** wrap the script in a Discord or Telegram bot so you can share a link from your phone. Checkpoint: friends can try it.
4. **Phase 4, fingerprints:** add voice isolation and a fingerprint engine (Panako or ShazamKit) for a small set of titles. Checkpoint: the no-dialogue clips in the benchmark improve.
5. **Phase 5, iPhone app:** share-sheet support first, then the screen recording extension, then the microphone. Checkpoint: the same benchmark clips work through the app.
6. **Phase 6, launch decision:** settle data licenses and platform terms before anything public.

First steps this week:

- [ ] Make a free OpenSubtitles account and get an API key
- [ ] Pick the first 50 titles for the index
- [ ] Install faster-whisper, yt-dlp and Meilisearch on the laptop and run each once
- [ ] Download 20 subtitle files a day until the first 50 are in
- [ ] Write the Phase 1 script in the repo's src folder

## What I couldn't verify

These came from Gemini's notes or from pages I couldn't fully read, so treat them as claims to test.

- **Under 2.5 seconds end to end:** a target, not a measured number. Downloading the clip may take longer than everything else.
- **Social clips sped up 1.15x to 1.25x:** plausible, but I found no source for those figures. The benchmark's edit tags will show the real mix.
- **"Costly per scan":** hosted speech-to-text is cheap (see Cost estimate). Voice isolation and fingerprinting may still be costly, and they haven't been measured.
- **TikTok's terms:** their terms page blocked automated reading, so I couldn't confirm the exact wording on downloading and scraping.
- **OpenSubtitles storage rules and plan prices:** not stated on the page I read.
- **ShazamKit on sped-up audio, and its pricing:** Apple's page doesn't say.
- **Weak subscription retention:** a reasonable guess with no data behind it.

## Sources

- [OpenSubtitles: About the API](https://opensubtitles.tawk.help/article/about-the-api)
- [YouTube Terms of Service](https://www.youtube.com/terms)
- [YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies)
- [YouTube Data API: captions.download](https://developers.google.com/youtube/v3/docs/captions/download)
- [Apple ShazamKit](https://developer.apple.com/shazamkit)
- [Apple forums: broadcast extension memory limit](https://developer.apple.com/forums/thread/651367)
- [Panako on GitHub](https://github.com/JorenSix/Panako)
- [Meilisearch on GitHub](https://github.com/meilisearch/meilisearch)
- [Groq: Whisper large v3 turbo](https://console.groq.com/docs/model/whisper-large-v3-turbo)
- [Cloudflare Workers AI: Whisper large v3 turbo](https://developers.cloudflare.com/workers-ai/models/whisper-large-v3-turbo)

## Note, Dec 24, 2026: what changed since this plan

The text above is kept as it was written on Dec 14. Where it differs from this note, this note wins. The reasons are in `docs/adr/` (0002 to 0004), and the steps are in `docs/build-plan.md`.

- **Sources:** movies and TV first. YouTube videos as sources come later.
- **Library:** 48 movies, Suits season 1 and Shameless (US) season 1, about 72 subtitle files. The plan to grow toward 500 titles is dropped until the benchmark passes.
- **Search:** SQLite plus a fuzzy re-rank, instead of Meilisearch.
- **Answers:** found, not sure (up to 3 labeled guesses) or not found (with a reason), with season and episode and "about N minutes in".
- **For friends:** a Discord command, answered by a Cloudflare Worker written in Rust, with an Azure server behind it that sleeps when idle.
- **Speed:** under 30 seconds for the hosted version, measured. It replaces the 2.5 second goal.
- **Cost:** $0 only. The hosted Whisper prices above are background. The benchmark reports how much of the free allowances a clip uses, not cost per 1,000 clips.
- **Limits:** clips of 60 seconds and 25 MB at most.
- **Benchmark:** 30 movie clips, 10 from Suits, 10 from Shameless and 10 decoys, with the pass rule in `AGENTS.md`.
- **After the bot:** a listening app that matches by sound (Phases 4 and 5).

Still unconfirmed: what OpenSubtitles' developer terms allow, whether the sites allow downloads from Azure, and whether everything fits the free plans. The full list is under "Open questions" in `docs/build-plan.md`.
