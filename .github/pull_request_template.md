<!-- Title starts with the step id from docs/build-plan.md, e.g. "P1.5 Parse SRT files into windows". -->

## What changed and why

## How it was tested

<!-- pytest and ruff check results; anything that still needs the laptop (GPU, real downloads, Meilisearch). -->

## Try it yourself

```
<one command>
```

## Anything I wasn't sure about

## Checklist

- [ ] Only the files this step needs changed
- [ ] The step's box in `docs/build-plan.md` is ticked with this PR number
- [ ] New code has tests; `pytest` and `ruff check` pass
- [ ] `git status` showed no data, audio, clip lists, keys or large files
- [ ] No new dependency, or it's pinned in `uv.lock` and the reason is above
- [ ] Reviewed with `engineering:code-review` and `security-review` (Claude agents) or a second agent's review (Antigravity); findings fixed or listed above
- [ ] Safety tests from `docs/threat-model.md` added first if this code handles links, media or bot messages
