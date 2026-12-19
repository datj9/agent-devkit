#!/usr/bin/env bash
# Shared helpers for devkit hooks. Sourced, not executed.
#
# Provides:
#   hook_log <hook-name> <verdict> <reason>
#     Append one JSONL entry to .claude/.devkit/hook-log.jsonl.
#     Caps log at 500 entries. Best-effort: never fails the caller.
#
#   emit_posttooluse <message>
#     Emit a PostToolUse hookSpecificOutput JSON with hookEventName set.
#
#   emit_pretooluse_deny <reason>
#     Emit a PreToolUse decision JSON that blocks the tool call.
#     Exit 1 after calling this to ensure Claude Code rejects.
#
#   devkit_project
#     Echo the project name recorded in devkit-plan.json by install.sh
#     (`--project <name>`), or nothing when absent/unreadable.
#
#   devkit_augment_path
#     Add common Node/Python install locations to PATH, so a hook launched
#     from a GUI with a stripped PATH can still find pnpm/yarn/npx/etc.
#
#   devkit_config <get|lines|enabled|ticket-pattern|remote> [key]
#     Thin wrapper over lib/devkit_config.py (the one shared config loader:
#     .devkit/config.json merged over ~/.config/agent-devkit/config.json).
#     Prints nothing and returns 1 when python3 or the loader is missing, so a
#     hook falls back to its neutral default instead of failing.

_devkit_hook_log_file() {
  local base
  base="${HOOK_LOG_FILE:-${CLAUDE_PROJECT_DIR:-$PWD}/.claude/.devkit/hook-log.jsonl}"
  printf '%s' "$base"
}

hook_log() {
  command -v jq >/dev/null 2>&1 || return 0
  local file
  file="$(_devkit_hook_log_file)"
  local dir="${file%/*}"
  mkdir -p "$dir" 2>/dev/null || return 0
  jq -nc \
    --arg ts "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
    --arg hook "$1" \
    --arg verdict "$2" \
    --arg reason "$3" \
    '{ts:$ts, hook:$hook, verdict:$verdict, reason:$reason}' \
    >> "$file" 2>/dev/null || return 0
  # Trim to last 500 entries
  if [ -f "$file" ]; then
    tail -n 500 "$file" > "$file.tmp" 2>/dev/null && mv "$file.tmp" "$file" 2>/dev/null || true
  fi
}

emit_posttooluse() {
  jq -nc --arg msg "$1" \
    '{hookSpecificOutput: {hookEventName: "PostToolUse", additionalContext: $msg}}'
}

emit_pretooluse_deny() {
  jq -nc --arg reason "$1" \
    '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $reason}}'
}

_devkit_plan_file() {
  local base
  base="${DEVKIT_PLAN_FILE:-${CLAUDE_PROJECT_DIR:-$PWD}/.claude/devkit-plan.json}"
  printf '%s' "$base"
}

devkit_project() {
  command -v jq >/dev/null 2>&1 || return 0
  local file
  file="$(_devkit_plan_file)"
  [ -r "$file" ] || return 0
  jq -r '.project // empty' "$file" 2>/dev/null || return 0
}

# Claude Code launched from a GUI gets a stripped PATH. Add common install
# locations so hooks can find pnpm/yarn/bun/npm/npx/python/pytest etc.
devkit_augment_path() {
  local extra
  extra="/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/local/sbin"
  extra="$extra:$HOME/.volta/bin"
  extra="$extra:$HOME/.local/share/pnpm"
  extra="$extra:$HOME/Library/pnpm"
  extra="$extra:$HOME/.local/share/fnm/aliases/default/bin"
  extra="$extra:$HOME/.fnm/aliases/default/bin"
  extra="$extra:$HOME/.asdf/shims"
  extra="$extra:$HOME/.nvm/versions/node/$(ls -1 "$HOME/.nvm/versions/node" 2>/dev/null | sort -V | tail -1)/bin"
  extra="$extra:$HOME/.npm-global/bin"
  extra="$extra:$HOME/.bun/bin"
  extra="$extra:$HOME/.cargo/bin"
  PATH="$PATH:$extra"
  export PATH
}

_DEVKIT_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../lib" 2>/dev/null && pwd)"

devkit_config() {
  local loader="${_DEVKIT_LIB_DIR:-}/devkit_config.py"
  [ -f "$loader" ] || return 1
  command -v python3 >/dev/null 2>&1 || return 1
  (cd "${CLAUDE_PROJECT_DIR:-$PWD}" 2>/dev/null && python3 "$loader" "$@")
}
