#!/bin/sh
# Tells a build-step session when it is time to hand off to a new one.
# Claude Code runs this as a hook, after each round of tool calls and on each message.
# It reads one thing: the token counts Claude Code writes in this session's own transcript.

# The one number to change. BUILD_STEP_HANDOFF_TOKENS, set in T3 Code's Claude settings, wins over it.
# Keep it at least 50000 under the size where Claude Code compacts by itself (about 367000 unless
# "Auto-compact after" is set), or the session gets summarized before it can hand off.
limit=${BUILD_STEP_HANDOFF_TOKENS:-200000}

# This runs after every round of tool calls, and starting a program is slow on Windows. So each awk
# below does in one go what would otherwise take a chain of small programs.
export LC_ALL=C

# From the hook's input: the event, whether the message names the skill, and the transcript's path.
hook=$(awk '
  { input = input $0 }

  function field(name,    text, value) {
    text = input
    while (match(text, "\"" name "\": *\"[^\"]*\"")) {
      value = substr(text, RSTART, RLENGTH)
      text = substr(text, RSTART + RLENGTH)
    }
    sub(/^"[^"]*": *"/, "", value)
    sub(/"$/, "", value)
    return value
  }

  END {
    # Subagents have their own, smaller context.
    if (index(input, "\"agent_id\":")) exit
    path = field("transcript_path")
    gsub(/\\\\/, "/", path)
    asked = index(field("prompt"), "build-step") ? "yes" : "no"
    print field("hook_event_name") "|" asked "|" path
  }')
[ -n "$hook" ] || exit 0
event=${hook%%|*}
hook=${hook#*|}
asked=${hook%%|*}
file=${hook#*|}
[ -f "$file" ] || file=/dev/null

# Only sessions that use the build-step skill.
case $event:$asked in
  UserPromptSubmit:yes) ;;
  *) grep -q 'skills[/\\]*build-step' "$file" || exit 0 ;;
esac

# The size of one request in a transcript: the "newest", or the "first".
# After a compaction the newest is 0, until the next request.
size() {
  awk -v which="$1" '
    index($0, "\"subtype\":\"compact_boundary\"") ||
    (index($0, "\"type\":\"assistant\"") && index($0, "\"usage\":{")) {
      if (index($0, "\"isSidechain\":true") || index($0, "\"model\":\"<synthetic>\"")) next
      request = $0
      if (which == "first") exit
    }

    function after_last(text, mark,    at) {
      while (at = index(text, mark)) text = substr(text, at + length(mark))
      return text
    }

    # One reply can take several model calls, for example with the advisor on. "usage" then adds them
    # all up and counts the same context more than once, so read only the last call in "iterations".
    function last_call(usage,    calls, call, found) {
      calls = after_last(usage, "\"iterations\":[")
      gsub(/"cache_creation":[{][^}]*[}]/, "\"x\":0", calls)
      sub(/\].*/, "", calls)
      while (match(calls, /[{][^{}]*[}]/)) {
        call = substr(calls, RSTART, RLENGTH)
        calls = substr(calls, RSTART + RLENGTH)
        if (index(call, "\"type\":\"message\"")) found = call
      }
      return found ? found : usage
    }

    function count(usage, name) {
      if (!match(usage, "\"" name "\":[0-9]*")) return 0
      return substr(usage, RSTART + length(name) + 3, RLENGTH - length(name) - 3) + 0
    }

    END {
      usage = after_last(request, "\"usage\":{")
      if (index(usage, "\"iterations\":[")) usage = last_call(usage)
      printf "%.0f\n", count(usage, "input_tokens") + count(usage, "cache_creation_input_tokens") \
        + count(usage, "cache_read_input_tokens") + count(usage, "output_tokens")
    }'
}
used=$(tail -c 4000000 "$file" | size newest)

if [ "$used" -ge "$limit" ]; then
  # A session that was already this full on its first request would only hand the problem on.
  first=$(size first <"$file")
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
