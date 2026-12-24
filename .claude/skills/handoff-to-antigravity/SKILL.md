---
name: handoff-to-antigravity
description: Run a build-plan step in Google Antigravity through its command-line tool (agy), like a Claude Code session but in Antigravity, then check its pull request and report back. Use when Terrell says something like "have Antigravity do step P1.5", "send P1.5 to Antigravity", "tell Antigravity to fix X on P1.5" or "how's Antigravity doing on P1.5". Only on Terrell's PC (bmn), where agy is installed. Inside T3 Code, use build-step instead.
---

# Run a build-plan step in Antigravity

Terrell should be able to say one plain thing, like **"have Antigravity do step P1.5"**, and get back a short summary and a pull request link. Follow-ups such as **"tell Antigravity to add a test for empty files"** continue the same Antigravity run, the way a Claude Code session keeps its context.

The usual path: Terrell asks in Claude Duet, Duet starts a Claude Code session on bmn (Remote Control, in `Documents\GitHub\video-shazam`), and that session follows this skill.

All the work goes through `run.sh` in this folder. Run it from the repo's main folder with bash (on Windows, Claude Code's Git Bash):

| Terrell says | You run |
|---|---|
| "have Antigravity do P1.5" | `bash .claude/skills/handoff-to-antigravity/run.sh start P1.5` |
| "tell Antigravity to ..." about P1.5 | `bash .claude/skills/handoff-to-antigravity/run.sh followup P1.5 "<his words>"` |
| "how's P1.5 going?" | `bash .claude/skills/handoff-to-antigravity/run.sh status P1.5` |
| the PR is merged or closed | `bash .claude/skills/handoff-to-antigravity/run.sh finish P1.5` |

Antigravity opens a pull request. Nobody merges it but Terrell.

**Model.** A headless `agy -p` run fails with `neither PlanModel nor RequestedModel specified` unless a model is chosen, so `run.sh` always passes `--model`. The default is `Gemini 4 Hydrogen (Medium)`. To use another, put `--model "<name>"` anywhere in the `run.sh` arguments, or set `AGY_MODEL` (the flag wins). Valid names today: `Gemini 4 Hydrogen` at Low, Medium, High or XHigh, written like `Gemini 4 Hydrogen (High)`. Run `agy -p hi --model x` to see the current list. Use the same model for `followup` as for `start`.

**Untested:** nobody has run this with the real `agy` yet. It was tried only with a fake `agy` in a Linux sandbox. After the first real run, fix anything wrong here and in `run.sh`.

## When to use it, and when not to

Use it only when all of these are true:

- Terrell asked for it, in his own words, for this step.
- The step is not ticked and is not an **Owner** step. `run.sh` checks both.
- No open pull request touches the same module. Run `gh pr list` and look at the files of any PR that might.
- You are on bmn. Claude Duet's cloud threads don't have agy.

Don't use it to get around a rule in `AGENTS.md`, or for a step you were asked to do yourself. If he names no step, find the one he means in `docs/build-plan.md` and confirm the id with him before starting.

## Before the first run (Terrell does these once)

1. Install the Antigravity CLI and run `agy` once in a normal terminal to sign in. A headless run with no saved sign-in fails with `authentication required`.
2. Check `agy --version`. Issue 76 (below) was reported partly fixed in 1.1.1, so that version or newer is better.
3. Decide what Antigravity may do without asking. Headless runs can't ask, so anything that needs approval is skipped ("soft-denied") and the run still exits 0. Antigravity reads allow rules from `~/.gemini/antigravity-cli/settings.json`. A starting point:

   ```json
   {
     "permissions": {
       "allow": [
         "command(git)",
         "command(regex:gh pr (create|view|list).*)",
         "command(regex:(python|python3|pytest|ruff)( .*)?)",
         "command(regex:pip install -e .*)"
       ]
     }
   }
   ```

   Show Terrell this block and let him add it himself; don't edit his settings file. Never use `--dangerously-skip-permissions`, and never add an allow rule for `gh pr merge` or for pushing to `main`.

## What `start` does

1. Checks that agy is installed and the step exists, isn't ticked and isn't an Owner step.
2. Makes a separate worktree next to the repo, `../video-shazam-agy-P1.5`, on a new branch from `origin/main` such as `antigravity/P1.5-write-srt-py-parse`. Antigravity works there, so it can't collide with your work.
3. Sends Antigravity a prompt that quotes the step and tells it to: follow `AGENTS.md`, do only this step on this branch, run `pytest` and `ruff check`, tick the step, push, open a pull request, never merge, and write a report file at `.handoff/P1.5-report.md` in the worktree.
4. Runs `agy -p ... --output-format json` with stdin closed and a timeout (30 minutes; set `AGY_TIMEOUT` to change it), saving stdout and stderr under `.handoff/P1.5/` in the repo. Git ignores `.handoff/`.
5. Saves the `conversation_id` from the JSON, so `followup` continues the same Antigravity conversation with `--conversation <id>`. If stdout was empty there's no id, and `followup` falls back to `--continue` (latest conversation; untested).
6. Prints the result, stderr, the report file and the PR list.

The run can take a while. Before starting it, tell Terrell in one line that Antigravity is working on the step.

## Check what happened

Don't trust the exit code alone. A run that was blocked or lost its output still exits 0. Look at all four things `run.sh` prints:

1. **status** from the JSON: `SUCCESS` is good; anything else, read `error`. If stdout was empty, that's issue 76; go on.
2. **stderr**: soft-denied actions, `authentication required`, other errors. A soft-denied action means part of the step may not have happened.
3. **The report file**: status, branch, PR link, what changed, test results, what was blocked.
4. **GitHub**, the real record: the PR list. Then read the diff with `gh pr diff <number>`.

Then review the diff against `AGENTS.md`: only the step's files changed, tests were added, no data, audio, keys or large files, the build-plan box is ticked, and the description follows the PR format. If something's wrong, send it back with `followup` and say what to fix, or leave a review comment. Never merge, and never push to Antigravity's branch yourself unless Terrell asks.

## Report to Terrell

Keep it short, like a Claude Code session ending:

- One line on what Antigravity did.
- The PR link, and whether `pytest` and `ruff` passed.
- Anything it was blocked from doing, or that you found wrong in the diff.
- Anything you couldn't confirm.

Leave the worktree in place so follow-ups keep working. Run `finish` only once the PR is merged or closed; it refuses if there are changes that aren't committed or pushed.

## Known problem: empty output (issue 76)

`agy -p` has been reported to finish its work but print nothing when another program runs it, which is how Claude Code runs it: https://github.com/google-antigravity/antigravity-cli/issues/76. What this skill does about it:

- **Stdin is closed** (`< /dev/null`), which reporters said stops a separate hang.
- **The prompt asks for a report file** in the worktree, so the result doesn't depend on stdout.
- **GitHub is the check that counts**: the branch and the PR are there or they aren't.
- (untested) Antigravity keeps a transcript of each conversation under `brain/<conversation_id>/.system_generated/logs/transcript.jsonl` in its data folder, which may show what happened.

If none of this works after an update, say so in `AGENTS.md` and stop using this skill until it's fixed.
