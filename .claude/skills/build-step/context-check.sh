#!/bin/sh
# Tells a build-step session when it is time to hand off to a new one.
# Claude Code runs this as a hook, after each round of tool calls and on each message.
# It reads one thing: the token counts Claude Code writes in this session's own transcript.

# The one number to change. BUILD_STEP_HANDOFF_TOKENS, set in T3 Code's Claude settings, wins over it.
# Keep it at least 50000 under the size where Claude Code compacts by itself (about 367000 unless
# "Auto-compact after" is set), or the session gets summarized before it can hand off.
limit=${BUILD_STEP_HANDOFF_TOKENS:-200000}

input=$(cat)
field() { printf '%s' "$input" | tr -d '\n' | sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p"; }

# Subagents have their own, smaller context.
case $input in *'"agent_id":'*) exit 0 ;; esac

event=$(field hook_event_name)
file=$(field transcript_path | sed 's/\\\\/\//g')
[ -f "$file" ] || file=/dev/null

# Only sessions that use the build-step skill.
case $event:$(field prompt) in
  UserPromptSubmit:*build-step*) ;;
  *) grep -q 'skills[/\\]*build-step' "$file" || exit 0 ;;
esac

# The size of each request, one line each. After a compaction, only the requests since then.
requests() {
  grep -e '"type":"assistant"' -e '"subtype":"compact_boundary"' |
    grep -e '"usage":{' -e '"subtype":"compact_boundary"' |
    grep -v -e '"isSidechain":true' -e '"model":"<synthetic>"'
}
# One reply can take several model calls, for example with the advisor on. "usage" then adds them all
# up and counts the same context more than once, so read only the last call in "iterations".
size() {
  usage=$(printf '%s' "$1" | sed 's/.*"usage":{//')
  case $usage in *'"iterations":['*)
    calls=$(printf '%s' "$usage" | sed 's/.*"iterations":\[//; s/"cache_creation":{[^}]*}/"x":0/g; s/\].*//')
    call=$(printf '%s' "$calls" | grep -o '{[^{}]*}' | grep '"type":"message"' | tail -n 1)
    [ -n "$call" ] && usage=$call ;;
  esac
  sum=0
  for part in input_tokens cache_creation_input_tokens cache_read_input_tokens output_tokens; do
    n=$(printf '%s' "$usage" | grep -o "\"$part\":[0-9]*" | head -n 1 | grep -o '[0-9]*$')
    sum=$((sum + ${n:-0}))
  done
  echo "$sum"
}
used=$(size "$(tail -c 4000000 "$file" | requests | tail -n 1)")

if [ "$used" -ge "$limit" ]; then
  # A session that was already this full on its first request would only hand the problem on.
  first=$(size "$(requests <"$file" | head -n 1)")
  if [ "$first" -ge $((limit * 3 / 4)) ]; then
    printf '{"hookSpecificOutput":{"hookEventName":"%s","additionalContext":"%s"}}\n' "$event" "Context check: this session holds $used tokens, past the handoff limit of $limit, and it already held $first on its first request. A new session would start just as full, so don't hand off and don't start one. Get to a safe point, stop, and tell the owner both numbers and which app tools were loaded from the start."
    exit 0
  fi
  text="Context check: this session holds $used tokens, past the handoff limit of $limit. Start nothing new. Get to a safe point, then follow Hand off to a new session in the build-step skill."
elif [ "$event" = UserPromptSubmit ]; then
  text="Context check is on: $used tokens now, handoff at $limit."
else
  exit 0
fi
printf '{"hookSpecificOutput":{"hookEventName":"%s","additionalContext":"%s"}}\n' "$event" "$text"
