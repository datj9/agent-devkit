#!/usr/bin/env bash
# Records what Claude Code just did for the statusline pet (devkit-statusline-pet.sh).
# Usage: pet-event.sh prompt|tool|error|waiting|done|subagent-start|subagent-stop
# Prints nothing and always exits 0: it costs no tokens and never blocks a tool.

plan="${CLAUDE_PROJECT_DIR:-$PWD}/.claude/devkit-plan.json"
pet_line="$(grep -m1 '"statusline_pet"' "$plan" 2>/dev/null)"
case "$pet_line" in *'"statusline_pet": "'[a-z]*) ;; *) exit 0 ;; esac
case "$pet_line" in *'"statusline_pet": "none"'*) exit 0 ;; esac
command -v jq >/dev/null 2>&1 || exit 0

state_dir="${DEVKIT_PET_STATE_DIR:-${CLAUDE_CONFIG_DIR:-${HOME:-}/.claude}/devkit-pet}"
case "$state_dir" in "" | /devkit-pet | /.claude/devkit-pet) exit 0 ;; esac
[ -L "$state_dir" ] && exit 0
mkdir -p -m 700 "$state_dir" 2>/dev/null
[ -d "$state_dir" ] || exit 0
# Every field gets a placeholder: `read` folds empty tab-separated fields together.
fields="$(jq -r '[.session_id // "default", .tool_name // "-", .agent_id // "-", (.is_interrupt // false)] | @tsv' 2>/dev/null)"
IFS=$'\t' read -r session tool agent interrupted <<< "$fields"
session="$(printf '%s' "${session:-default}" | tr -cd 'a-zA-Z0-9_-')"
tool="$(printf '%s' "$tool" | tr -cd 'a-zA-Z0-9_')"
agent="$(printf '%s' "$agent" | tr -cd 'a-zA-Z0-9_-')"
[ "$agent" = "-" ] && agent=""
event="$1"

case "$event" in
  subagent-start | subagent-stop)
    agents_dir="$state_dir/devkit-pet-agents-$session"
    [ -n "$agent" ] || exit 0
    if [ "$event" = "subagent-start" ]; then
      mkdir -p "$agents_dir" 2>/dev/null && : > "$agents_dir/$agent" 2>/dev/null
    else
      rm -f "$agents_dir/$agent" 2>/dev/null
    fi
    exit 0
    ;;
  error) [ "$interrupted" = "true" ] && exit 0 ;;  # Esc is not a failure
  prompt | tool | waiting | done) ;;
  *) exit 0 ;;
esac

event_file="$state_dir/devkit-pet-event-$session.txt"
printf '%s %s %s\n' "$event" "${tool:--}" "$(date +%s)" > "$event_file.$$" 2>/dev/null \
  && mv -f "$event_file.$$" "$event_file" 2>/dev/null
exit 0
