#!/usr/bin/env bash
# devkit-identity.sh — manage ~/.claude/devkit-identity.json
# Identity = who this engineer is, for team-context skills (/inbox /request /claim /team).
# Compatible with bash 3.2+ (macOS default). Requires jq.
set -euo pipefail

IDENTITY_FILE="${DEVKIT_IDENTITY_FILE:-$HOME/.claude/devkit-identity.json}"

# Roles: "key|label" pairs (bash 3.2 — no assoc arrays)
ROLES="backend|Backend engineer (APIs, services)
frontend|Frontend engineer (web, UI)
solution-architect|Solution architect (cross-service decisions)
ai|AI engineer (agents, LLM services)
devops|DevOps engineer (infra, CI/CD)
qa|QA engineer (test plans, verification)"

# Optional space-separated list of codebase names, used only for a typo hint.
KNOWN_PROJECTS="${DEVKIT_KNOWN_PROJECTS:-}"

# ── TTY styling (degrade to plain when not a terminal) ───────────
if [ -t 1 ]; then
  BOLD=$'\033[1m'; DIM=$'\033[2m'; CYAN=$'\033[36m'; GREEN=$'\033[32m'
  YELLOW=$'\033[33m'; RED=$'\033[31m'; RESET=$'\033[0m'
else
  BOLD=""; DIM=""; CYAN=""; GREEN=""; YELLOW=""; RED=""; RESET=""
fi

usage() {
  cat <<EOF
${BOLD}devkit-identity.sh${RESET} — who am I, for team-context skills

Usage:
  devkit-identity.sh ${CYAN}setup${RESET}
      Interactive wizard: name, role picker, projects, Notion person.
      Defaults pulled from git config. Recommended for first-time setup.
  devkit-identity.sh ${CYAN}check${RESET}
      Exit 0 if a valid identity exists (name + valid role), else exit 1.
  devkit-identity.sh ${CYAN}get${RESET}
      Print the identity JSON to stdout. Exit 1 if missing.
  devkit-identity.sh ${CYAN}set${RESET} --name <name> --role <role> \\
      [--projects p1,p2] [--notion-person <email>]
      Non-interactive create/update (for scripts and agents).

Roles: backend frontend solution-architect ai devops qa
EOF
}

require_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "${RED}error:${RESET} jq is required (brew install jq)" >&2
    exit 1
  fi
}

role_keys() { printf '%s\n' "$ROLES" | cut -d'|' -f1; }

valid_role() {
  local r
  for r in $(role_keys); do
    [ "$r" = "$1" ] && return 0
  done
  return 1
}

write_identity() {
  # $1 name, $2 role, $3 projects-csv, $4 notion_person
  mkdir -p "$(dirname "$IDENTITY_FILE")"
  jq -n \
    --arg name "$1" --arg role "$2" \
    --arg projects "$3" --arg notion_person "$4" \
    '{
      name: $name,
      role: $role,
      projects: ($projects | if . == "" then [] else split(",") end),
      notion_person: $notion_person
    }' > "$IDENTITY_FILE.tmp"
  mv "$IDENTITY_FILE.tmp" "$IDENTITY_FILE"
}

# ── setup: interactive wizard ────────────────────────────────────
cmd_setup() {
  require_jq
  if [ ! -t 0 ]; then
    echo "${RED}error:${RESET} setup is interactive — run it in a terminal," >&2
    echo "or use: devkit-identity.sh set --name <n> --role <r>" >&2
    exit 1
  fi

  # Defaults: existing identity > git config
  local def_name="" def_role="" def_projects="" def_person=""
  if [ -f "$IDENTITY_FILE" ]; then
    def_name=$(jq -r '.name // empty' "$IDENTITY_FILE" 2>/dev/null || true)
    def_role=$(jq -r '.role // empty' "$IDENTITY_FILE" 2>/dev/null || true)
    def_projects=$(jq -r '(.projects // []) | join(",")' "$IDENTITY_FILE" 2>/dev/null || true)
    def_person=$(jq -r '.notion_person // empty' "$IDENTITY_FILE" 2>/dev/null || true)
  fi
  local git_email
  git_email=$(git config user.email 2>/dev/null || true)
  [ -n "$def_person" ] || def_person="$git_email"
  # name default: local part of email (dat.nguyen@... -> dat.nguyen)
  [ -n "$def_name" ] || def_name="${git_email%%@*}"

  echo ""
  echo "${BOLD}${CYAN}── agent-devkit · who are you? ─────────────────────${RESET}"
  echo "${DIM}Used by /inbox /request /claim to route team requests.${RESET}"
  echo ""

  # Name
  local name=""
  while [ -z "$name" ]; do
    printf '%s' "${BOLD}Name${RESET} ${DIM}(firstname.lastname)${RESET} [${GREEN}${def_name}${RESET}]: "
    read -r name
    name="${name:-$def_name}"
    [ -n "$name" ] || echo "  ${YELLOW}name can't be empty${RESET}"
  done

  # Role — numbered menu
  echo ""
  echo "${BOLD}Role${RESET}"
  local i=1 key label line
  while IFS='|' read -r key label; do
    if [ "$key" = "$def_role" ]; then
      printf '  %s%d)%s %-20s %s%s%s  %s(current)%s\n' "$CYAN" "$i" "$RESET" "$key" "$DIM" "$label" "$RESET" "$GREEN" "$RESET"
    else
      printf '  %s%d)%s %-20s %s%s%s\n' "$CYAN" "$i" "$RESET" "$key" "$DIM" "$label" "$RESET"
    fi
    i=$((i + 1))
  done <<EOF
$ROLES
EOF
  local role="" pick total
  total=$(role_keys | wc -l | tr -d ' ')
  while [ -z "$role" ]; do
    printf '%s' "Pick ${CYAN}1-${total}${RESET}: "
    read -r pick
    if printf '%s' "$pick" | grep -Eq '^[0-9]+$' && [ "$pick" -ge 1 ] && [ "$pick" -le "$total" ]; then
      role=$(role_keys | sed -n "${pick}p")
    else
      echo "  ${YELLOW}enter a number between 1 and ${total}${RESET}"
    fi
  done

  # Projects — comma list with known options shown
  echo ""
  if [ -n "$KNOWN_PROJECTS" ]; then
    echo "${BOLD}Projects${RESET} ${DIM}(comma-separated; known: ${KNOWN_PROJECTS// /, })${RESET}"
  else
    echo "${BOLD}Projects${RESET} ${DIM}(comma-separated codebase names)${RESET}"
  fi
  printf '%s' "Projects [${GREEN}${def_projects:-none}${RESET}]: "
  local projects
  read -r projects
  projects="${projects:-$def_projects}"
  projects=$(printf '%s' "$projects" | tr -d ' ')
  local p
  if [ -n "$KNOWN_PROJECTS" ]; then
    for p in $(printf '%s' "$projects" | tr ',' ' '); do
      case " $KNOWN_PROJECTS " in
        *" $p "*) ;;
        *) echo "  ${YELLOW}note:${RESET} '$p' is not a known codebase — keeping it anyway" ;;
      esac
    done
  fi

  # Notion person
  echo ""
  printf '%s' "${BOLD}Notion person${RESET} ${DIM}(workspace email)${RESET} [${GREEN}${def_person}${RESET}]: "
  local person
  read -r person
  person="${person:-$def_person}"

  # Confirm
  echo ""
  echo "${BOLD}${CYAN}── Review ────────────────────────────────────────────${RESET}"
  echo "  name:          ${GREEN}${name}${RESET}"
  echo "  role:          ${GREEN}${role}${RESET}"
  echo "  projects:      ${GREEN}${projects:-—}${RESET}"
  echo "  notion person: ${GREEN}${person:-—}${RESET}"
  printf '%s' "Save? [${GREEN}Y${RESET}/n]: "
  local confirm
  read -r confirm
  case "$confirm" in
    n|N|no|NO) echo "${YELLOW}aborted — nothing written${RESET}"; exit 1 ;;
  esac

  write_identity "$name" "$role" "$projects" "$person"
  echo ""
  echo "${GREEN}✓ identity saved${RESET} -> $IDENTITY_FILE"
  echo "${DIM}Next: register on the team roster so others can find you — run /team register${RESET}"
}

cmd_check() {
  require_jq
  [ -f "$IDENTITY_FILE" ] || { echo "no identity at $IDENTITY_FILE — run: devkit-identity.sh setup" >&2; exit 1; }
  local name role
  name=$(jq -r '.name // empty' "$IDENTITY_FILE" 2>/dev/null || true)
  role=$(jq -r '.role // empty' "$IDENTITY_FILE" 2>/dev/null || true)
  if [ -z "$name" ] || [ -z "$role" ] || ! valid_role "$role"; then
    echo "invalid identity (need name + valid role) at $IDENTITY_FILE — run: devkit-identity.sh setup" >&2
    exit 1
  fi
  echo "ok: $name ($role)"
}

cmd_get() {
  require_jq
  [ -f "$IDENTITY_FILE" ] || { echo "no identity at $IDENTITY_FILE — run: devkit-identity.sh setup" >&2; exit 1; }
  jq . "$IDENTITY_FILE"
}

cmd_set() {
  require_jq
  local name="" role="" projects="" notion_person=""

  while [ $# -gt 0 ]; do
    case "$1" in
      --name)          name="${2:-}"; shift 2 ;;
      --role)          role="${2:-}"; shift 2 ;;
      --projects)      projects="${2:-}"; shift 2 ;;
      --notion-person) notion_person="${2:-}"; shift 2 ;;
      *) echo "${RED}error:${RESET} unknown flag $1" >&2; usage; exit 1 ;;
    esac
  done

  # Merge with existing values so partial updates work
  if [ -f "$IDENTITY_FILE" ]; then
    [ -n "$name" ]          || name=$(jq -r '.name // empty' "$IDENTITY_FILE")
    [ -n "$role" ]          || role=$(jq -r '.role // empty' "$IDENTITY_FILE")
    [ -n "$projects" ]      || projects=$(jq -r '(.projects // []) | join(",")' "$IDENTITY_FILE")
    [ -n "$notion_person" ] || notion_person=$(jq -r '.notion_person // empty' "$IDENTITY_FILE")
  fi

  if [ -z "$name" ] || [ -z "$role" ]; then
    echo "${RED}error:${RESET} --name and --role are required" >&2
    usage
    exit 1
  fi
  if ! valid_role "$role"; then
    echo "${RED}error:${RESET} invalid role '$role' (valid: $(role_keys | tr '\n' ' '))" >&2
    exit 1
  fi

  write_identity "$name" "$role" "$projects" "$notion_person"
  echo "identity saved: $name ($role) -> $IDENTITY_FILE"
}

case "${1:-}" in
  setup) cmd_setup ;;
  check) cmd_check ;;
  get)   cmd_get ;;
  set)   shift; cmd_set "$@" ;;
  -h|--help|help) usage; exit 0 ;;
  "")    usage; exit 1 ;;
  *) echo "${RED}error:${RESET} unknown command ${1}" >&2; usage; exit 1 ;;
esac
