#!/usr/bin/env bash
# Start or continue an Antigravity (agy) run on one build-plan step.
#
#   bash run.sh start <step-id>                  e.g. bash run.sh start P1.5
#   bash run.sh followup <step-id> "<message>"   e.g. bash run.sh followup P1.5 "Add a test for empty files"
#   bash run.sh status <step-id>
#   bash run.sh finish <step-id>                 remove the worktree once the PR is merged or closed
#
# Model: agy has no default model unless one is saved in its settings, and a headless run
# fails without one. So every run passes --model. Pick it, strongest first:
#   bash run.sh --model "Gemini 4 Hydrogen (High)" start P1.5   (a flag, anywhere in the args)
#   AGY_MODEL="Gemini 4 Hydrogen (High)" bash run.sh start P1.5   (an environment variable)
#   otherwise "Gemini 4 Hydrogen (Medium)"
# Run `agy -p hi --model x` to see the list of valid names.
#
# Run it from the repo's main folder. Untested end to end: see SKILL.md.
set -uo pipefail

model="${AGY_MODEL:-Gemini 4 Hydrogen (Medium)}"

# Pull --model out of the arguments so the rest keep their positions.
rest=()
while [ $# -gt 0 ]; do
  case "$1" in
    --model) model="${2:?--model needs a model name}"; shift 2 ;;
    --model=*) model="${1#--model=}"; shift ;;
    *) rest+=("$1"); shift ;;
  esac
done
set -- ${rest[@]+"${rest[@]}"}

cmd="${1:?start, followup, status or finish}"
step="${2:?step id, like P1.5}"
repo="$(git rev-parse --show-toplevel)"
state="$repo/.handoff/$step"
worktree="$(dirname "$repo")/video-shazam-agy-$step"
timeout="${AGY_TIMEOUT:-30m}"
py="$(command -v python3 || command -v python)"

die() { echo "$*" >&2; exit 1; }

# The step's line in the build plan, like "- [ ] P1.5 Write `srt.py`: parse ..."
step_line() { grep -E "^- \[[ x]\] (~~)?${step//./\\.} " "$repo/docs/build-plan.md" | head -1; }

slug_for() {
  step_line | sed -E 's/^- \[[ x]\] [^ ]+ //; s/\*\*Owner:\*\*//; s/[^A-Za-z0-9 ]+/ /g' |
    tr 'A-Z' 'a-z' | awk '{for(i=1;i<=NF&&i<=4;i++) printf "%s%s", (i>1?"-":""), $i}'
}

run_agy() {  # $1 = prompt, the rest = extra agy flags (may be none)
  local prompt="$1"; shift
  local n; n=$(date +%Y%m%d-%H%M%S)
  local out="$state/$n-out.json" err="$state/$n-err.log"
  echo "Running Antigravity on $step in $worktree (model: $model, timeout $timeout)..."
  # stdin closed and output saved to files: see "Known problem" in SKILL.md
  ( cd "$worktree" && agy -p "$prompt" --model "$model" "$@" --output-format json --print-timeout "$timeout" < /dev/null > "$out" 2> "$err" )
  local code=$?
  echo "exit code: $code"
  if [ -s "$out" ]; then
    "$py" - "$out" "$state/conversation_id" <<'PY'
import json, sys
try:
    d = json.loads(open(sys.argv[1], encoding="utf-8").read(), strict=False)
except ValueError:
    print("Could not read the JSON result; check the report file and GitHub.")
    sys.exit(0)
print("status:", d.get("status"), d.get("error") or "")
cid = d.get("conversation_id")
if cid:
    open(sys.argv[2], "w").write(cid)
    print("conversation_id saved:", cid)
print("--- Antigravity's answer ---")
print((d.get("response") or "")[:4000])
PY
  else
    echo "stdout was empty (possibly issue 76). Relying on the report file and GitHub."
  fi
  [ -s "$err" ] && { echo "--- stderr (look for denied actions) ---"; tail -n 40 "$err"; }
  show_status
  return $code
}

show_status() {
  local branch; branch="$(cat "$state/branch" 2>/dev/null)"
  echo "--- report file ---"
  cat "$worktree/.handoff/$step-report.md" 2>/dev/null || echo "none yet at $worktree/.handoff/$step-report.md"
  echo "--- pull requests on $branch ---"
  gh pr list --head "$branch" --state all 2>/dev/null || echo "gh pr list failed"
}

case "$cmd" in
  start)
    command -v agy >/dev/null 2>&1 || die "agy is not installed or not on PATH."
    line="$(step_line)"; [ -n "$line" ] || die "No step $step in docs/build-plan.md."
    case "$line" in "- [x]"*) die "Step $step is already ticked.";; esac
    case "$line" in *"**Owner:**"*) die "Step $step is an Owner step for Terrell, not an agent.";; esac
    [ -d "$worktree" ] && die "$worktree already exists. Use followup, or finish it first."
    branch="antigravity/$step-$(slug_for)"
    git -C "$repo" fetch -q origin "+refs/heads/main:refs/remotes/origin/main" || die "git fetch failed."
    git -C "$repo" worktree add -q "$worktree" -b "$branch" origin/main || die "Could not make the worktree."
    mkdir -p "$state" "$worktree/.handoff"
    echo "$branch" > "$state/branch"
    prompt="You are working on build-plan step $step in this repository. The step reads:
$line

1. Read AGENTS.md and step $step in docs/build-plan.md first, and follow them.
2. You are on branch $branch. Stay on it. Do only step $step; don't change anything the step doesn't need.
3. Run pytest and ruff check, and fix what fails.
4. Tick step $step in docs/build-plan.md, commit with a message starting '$step', and push the branch.
5. Open a pull request into main with a title starting '$step' and the description format in AGENTS.md.
6. Never merge, never push to main, never use --force.
7. When you finish, or if you get stuck or an action is blocked, write .handoff/$step-report.md with these lines:
   status: done or blocked
   branch:
   pr: the pull request link, or none
   changed: what you changed, in plain words
   tests: the pytest and ruff results
   blocked: any action you couldn't take, or none"
    run_agy "$prompt"
    ;;
  followup)
    msg="${3:?the follow-up message, in quotes}"
    [ -d "$worktree" ] || die "No worktree for $step. Start it first."
    if [ -s "$state/conversation_id" ]; then
      flags=(--conversation "$(cat "$state/conversation_id")")
    else
      echo "No saved conversation id (stdout was empty last time). Using --continue, which picks the latest conversation (untested)."
      flags=(--continue)
    fi
    run_agy "$msg

When you're done, update .handoff/$step-report.md, push the branch, and don't merge." "${flags[@]}"
    ;;
  status)
    show_status
    ;;
  finish)
    [ -d "$worktree" ] || die "No worktree for $step."
    rm -rf "$worktree/.handoff"
    if [ -n "$(git -C "$worktree" status --porcelain)" ]; then
      git -C "$worktree" status --short
      die "The worktree has changes that aren't committed. Ask Antigravity to commit and push them (followup), or look at them first."
    fi
    if [ -n "$(git -C "$worktree" log --oneline '@{u}..' 2>/dev/null)" ] || ! git -C "$worktree" rev-parse -q --verify '@{u}' >/dev/null; then
      die "The branch has commits that aren't pushed to GitHub. Ask Antigravity to push them first."
    fi
    git -C "$repo" worktree remove "$worktree" && rm -rf "$state" && echo "Removed $worktree. The branch and PR stay on GitHub."
    ;;
  *)
    die "Unknown command $cmd. Use start, followup, status or finish."
    ;;
esac
