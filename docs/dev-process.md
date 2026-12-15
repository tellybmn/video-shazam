# How dev teams build software, and how this repo follows it

Copied from the Claude Doc "How dev teams build software: a video learning path" (Dec 14, 2026). Eight videos, about 1 hour 47 minutes, in the order a feature goes from idea to production. Takeaways come from the transcripts.

| # | Stage | Video | How this repo applies it |
| --- | --- | --- | --- |
| 1 | Requirements, backlog | [Agile Product Ownership in a Nutshell](https://www.youtube.com/watch?v=502ILHjX9EE) (Henrik Kniberg, 15:51) | One ranked list of steps in `docs/build-plan.md`; the first spike is "can Whisper plus subtitle search match one real clip?" |
| 2 | Spec and design doc | [Spec-Driven Development: AI Assisted Coding Explained](https://www.youtube.com/watch?v=mViFYTwWvcM) (IBM Technology, 8:59) | Write a short spec (input, output, failures, three test cases) before an agent builds a module; contracts live in `AGENTS.md` |
| 3 | Pull request review | [Code Review Tips](https://www.youtube.com/watch?v=Y9sp8gONv9M) (Cody Engel, 12:08) | Review every agent PR tests first, then the code; ask questions, don't just approve |
| 4 | Branches and CI | [Continuous Integration vs Feature Branch Workflow](https://www.youtube.com/watch?v=v4Ijkq6Myfc) (Dave Farley, 17:31) | Small branches merged often; new matchers behind a flag so `main` always works |
| 5 | Testing | [How To Write Unit Tests (The Right Way)](https://www.youtube.com/watch?v=aId-WLZnvkw) (Cody Engel, 14:25) | Fake downloads and the search server; test behavior, one idea per test |
| 6 | Releasing | [Continuous Deployment or Continuous Delivery?](https://www.youtube.com/watch?v=mBzDPRgue6s) (Dave Farley, 11:35) | Keep `main` releasable; try the private bot with a few friends |
| 7 | Incidents | [Blameless Postmortem Culture](https://www.youtube.com/watch?v=Fv0nwb1Qn6A) (Clément Mihailescu, 9:23) | For each wrong match: what happened, root cause, how we could have caught it, where we got lucky, what stops it next time. Add the clip to the benchmark |
| 8 | AI-assisted workflow | [All Code Is Slop (Except Mine)](https://www.youtube.com/watch?v=O_zcc6Xl12g) (Lauren Tan, 17:31) | Automatic checks before agents write much; turn every repeated agent mistake into a rule or a CI check |

Monitoring and on-call come up only in video 7, so that stage is the thinnest.

## How the agents are held to it

Written rules only work if something checks them. This is where each rule is enforced.

| Rule | Written in | Enforced by |
| --- | --- | --- |
| Never push to `main` | `AGENTS.md` | Ruleset on `main` with no bypass (P0.10); Antigravity deny rule on the laptop |
| Tests and lint pass | `AGENTS.md` | CI workflow (P0.5), made a required check |
| No keys committed | `AGENTS.md` | Secret scanning with push protection (P0.10); gitleaks on every commit and on full history in CI |
| Pinned, reviewed packages | `AGENTS.md` | Dependabot (`.github/dependabot.yml`, P0.10) |
| Safe input handling | `docs/threat-model.md` | CodeQL (P0.10), abuse-case tests |
| PR format and step id | `AGENTS.md` | `.github/pull_request_template.md`; review by the owner |
| No data, audio or clip lists | `AGENTS.md` | `.gitignore`, plus the `forbid-data-files` pre-commit hook, which CI also runs |
| Only the owner merges | `AGENTS.md` | Not enforceable on GitHub: agents use the owner's account. Antigravity's deny rule on the laptop covers `gh pr merge` |
| Strangers' text is data | `AGENTS.md` | Agent rules, plus approval for outside contributors' workflows (P0.10) |

## Security across the stages

| Stage | Security step |
| --- | --- |
| Specs and backlog | Abuse cases next to user stories (see `docs/threat-model.md`) |
| Design | Threat model with STRIDE before building |
| Code review | Check for secrets, unsafe input handling and new packages |
| CI | Secret scanning, Dependabot and CodeQL on every pull request |
| Testing | Tests that feed in bad links and oversized files |
| Release | Least-privilege keys, a secrets manager, a way to roll back |
| Monitoring | Privacy-safe logs, alerts on cost spikes, blameless postmortems |
