#!/bin/bash
# Enforces configurable branch naming: <type>/<ticket-id> or <type>/<slug>
#
# Ticket ids: with no config, any [A-Z][A-Z0-9]+-<n> id is accepted, and so is
# a lowercase slug with no ticket at all (feat/login-timeout). Set
# `ticket_prefixes` in .devkit/config.json (or git_workflow.ticket_pattern in
# .claude/devkit-plan.json) to require a ticket with those prefixes.
#
# A branch may also skip the ticket entirely when it matches
# git_workflow.ticketless_branch_pattern (default: chore/deps, chore/deps-<suffix>).
# That exists for recurring chores with no ticket of their own - /deps package
# upgrades are the case it was added for. Set the key to "" to disable it.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=_lib.sh
. "$SCRIPT_DIR/_lib.sh"

if ! command -v jq &>/dev/null; then
  echo "Warning: jq not installed - branch name validation skipped. Install jq to enable this check." >&2
  exit 0
fi

PAYLOAD=$(cat)
COMMAND=$(echo "$PAYLOAD" | jq -r '.tool_input.command // ""' 2>/dev/null)

if ! echo "$COMMAND" | grep -qE "git (checkout -b|switch -c)"; then
  exit 0
fi

CREATE_ARGS=$(echo "$COMMAND" | grep -oE "(checkout -b|switch -c)[[:space:]]+\S+([[:space:]]+\S+)?" | head -1)
BRANCH=$(echo "$CREATE_ARGS" | awk '{print $3}')
START_POINT=$(echo "$CREATE_ARGS" | awk '{print $4}')

if [ -z "$BRANCH" ]; then
  exit 0
fi

# Anything that isn't a start-point (shell operator, flag) means "branch off HEAD"
case "$START_POINT" in
  -*|"&&"|"||"|";"|"|") START_POINT="" ;;
esac

CONFIG_PATH="${CLAUDE_PROJECT_DIR:-$(pwd)}/.claude/devkit-plan.json"
DEFAULT_BRANCH_TYPES="feat|cr|fix|bugfix|test|chore|docs|devops|release|refactor|hotfix"
# Neutral default: any ticket id, or none. ticket_prefixes narrows it and makes
# the ticket mandatory.
CONFIG_PREFIXES="$(devkit_config get ticket_prefixes 2>/dev/null | jq -r 'if type == "array" then join(",") else "" end' 2>/dev/null)"
DEFAULT_TICKET_PATTERN="$(devkit_config ticket-pattern 2>/dev/null)"
[ -z "$DEFAULT_TICKET_PATTERN" ] && DEFAULT_TICKET_PATTERN="[A-Z][A-Z0-9]+-[0-9]+"
REQUIRE_TICKET=0
[ -n "$CONFIG_PREFIXES" ] && REQUIRE_TICKET=1
DEFAULT_TICKETLESS_PATTERN="chore/deps(-[a-z0-9._-]+)?"
DEFAULT_BRANCH_EXAMPLES="feat/PROJ-123, fix/login-timeout"
if [ "$REQUIRE_TICKET" -eq 1 ]; then
  DEFAULT_PREFIX_DOC="$CONFIG_PREFIXES (ticket_prefixes in .devkit/config.json)"
else
  DEFAULT_PREFIX_DOC="any [A-Z][A-Z0-9]+-<n> id, or a lowercase slug with no ticket. Set ticket_prefixes in .devkit/config.json to require one."
fi

BRANCH_TYPES="$DEFAULT_BRANCH_TYPES"
TICKET_PATTERN="$DEFAULT_TICKET_PATTERN"
TICKETLESS_PATTERN="$DEFAULT_TICKETLESS_PATTERN"
BRANCH_EXAMPLES="$DEFAULT_BRANCH_EXAMPLES"
PREFIX_DOC="$DEFAULT_PREFIX_DOC"

if [ -f "$CONFIG_PATH" ]; then
  if ! jq -e . "$CONFIG_PATH" >/dev/null 2>&1; then
    echo "Invalid git workflow config: $CONFIG_PATH"
    echo "Fix .claude/devkit-plan.json before creating branches."
    exit 1
  fi

  CONFIG_BRANCH_TYPES=$(jq -r '(.git_workflow.branch_types // []) | map(select(type == "string" and test("^[A-Za-z0-9_-]+$"))) | join("|")' "$CONFIG_PATH")
  INVALID_BRANCH_TYPES=$(jq -r '(.git_workflow.branch_types // []) | map(select(type != "string" or (test("^[A-Za-z0-9_-]+$") | not))) | join(", ")' "$CONFIG_PATH")
  CONFIG_TICKET_PATTERN=$(jq -r '.git_workflow.ticket_pattern // empty' "$CONFIG_PATH")
  CONFIG_BRANCH_EXAMPLES=$(jq -r '(.git_workflow.branch_examples // []) | map(select(type == "string" and length > 0)) | join(", ")' "$CONFIG_PATH")
  CONFIG_PREFIX_DOC=$(jq -r '.git_workflow.ticket_prefixes_doc // empty' "$CONFIG_PATH")

  if [ -n "$INVALID_BRANCH_TYPES" ]; then
    echo "Invalid branch types in .claude/devkit-plan.json: $INVALID_BRANCH_TYPES"
    echo "Branch types may only contain letters, numbers, underscores, and hyphens."
    exit 1
  fi

  # An explicit "" disables the ticketless exception, so absent and empty differ
  if jq -e '.git_workflow | has("ticketless_branch_pattern")' "$CONFIG_PATH" >/dev/null 2>&1; then
    TICKETLESS_PATTERN=$(jq -r '.git_workflow.ticketless_branch_pattern // ""' "$CONFIG_PATH")
  fi

  [ -n "$CONFIG_BRANCH_TYPES" ] && BRANCH_TYPES="$CONFIG_BRANCH_TYPES"
  if [ -n "$CONFIG_TICKET_PATTERN" ]; then
    TICKET_PATTERN="$CONFIG_TICKET_PATTERN"
    REQUIRE_TICKET=1
  fi
  [ -n "$CONFIG_BRANCH_EXAMPLES" ] && BRANCH_EXAMPLES="$CONFIG_BRANCH_EXAMPLES"
  [ -n "$CONFIG_PREFIX_DOC" ] && PREFIX_DOC="$CONFIG_PREFIX_DOC"
fi

if [ "$REQUIRE_TICKET" -eq 1 ]; then
  PATTERN="^($BRANCH_TYPES)/($TICKET_PATTERN)$"
else
  PATTERN="^($BRANCH_TYPES)/(($TICKET_PATTERN)|[a-z0-9][a-z0-9._-]*)$"
fi
echo "" | grep -qE "$PATTERN" >/dev/null 2>&1
GREP_RC=$?
if [ "$GREP_RC" -gt 1 ]; then
  echo "Invalid ticket pattern in .claude/devkit-plan.json: $TICKET_PATTERN"
  exit 1
fi

BRANCH_VALID=0
echo "$BRANCH" | grep -qE "$PATTERN" && BRANCH_VALID=1

if [ "$BRANCH_VALID" -eq 0 ] && [ -n "$TICKETLESS_PATTERN" ]; then
  TICKETLESS_MATCH="^($TICKETLESS_PATTERN)$"
  echo "" | grep -qE "$TICKETLESS_MATCH" >/dev/null 2>&1
  TICKETLESS_RC=$?
  if [ "$TICKETLESS_RC" -gt 1 ]; then
    echo "Invalid ticketless branch pattern in .claude/devkit-plan.json: $TICKETLESS_PATTERN"
    exit 1
  fi
  echo "$BRANCH" | grep -qE "$TICKETLESS_MATCH" && BRANCH_VALID=1
fi

if [ "$BRANCH_VALID" -eq 0 ]; then
  echo "Invalid branch name: '$BRANCH'"
  if [ "$REQUIRE_TICKET" -eq 1 ]; then
    echo "Required: <type>/<ticket-id>"
  else
    echo "Required: <type>/<ticket-id> or <type>/<lowercase-slug>"
  fi
  echo "Ticket pattern: $TICKET_PATTERN"
  echo "Examples: $BRANCH_EXAMPLES"
  echo "Valid types: $(echo "$BRANCH_TYPES" | tr '|' ', ')"
  echo "Ticket prefixes: $PREFIX_DOC"
  if [ -n "$TICKETLESS_PATTERN" ]; then
    echo "Ticketless branches allowed: $TICKETLESS_PATTERN"
  fi
  echo "Edit .claude/devkit-plan.json git_workflow to customize."
  exit 1
fi

# hotfix ships straight to production - it may only branch off master/main
if [ "${BRANCH%%/*}" = "hotfix" ]; then
  BASE="$START_POINT"
  if [ -z "$BASE" ]; then
    # symbolic-ref also resolves an unborn branch (fresh repo, no commits yet)
    BASE=$(git -C "${CLAUDE_PROJECT_DIR:-$(pwd)}" symbolic-ref --short HEAD 2>/dev/null)
    if [ -z "$BASE" ] || [ "$BASE" = "HEAD" ]; then
      echo "Cannot determine the base branch for '$BRANCH'."
      echo "hotfix branches may only be created from 'master' or 'main'."
      echo "Check out master/main first, or name the base explicitly: git checkout -b $BRANCH main"
      exit 1
    fi
  fi

  # Accept remote-qualified bases (origin/main, refs/heads/master)
  if ! echo "$BASE" | grep -qE '^(refs/heads/|refs/remotes/[^/]+/|[A-Za-z0-9._-]+/)?(master|main)$'; then
    echo "Invalid base branch for '$BRANCH': '$BASE'"
    echo "hotfix branches may only be created from 'master' or 'main'."
    echo "Use a different type (e.g. fix/, bugfix/) when branching off '$BASE'."
    exit 1
  fi
fi

echo "Branch '$BRANCH' is valid."
exit 0
