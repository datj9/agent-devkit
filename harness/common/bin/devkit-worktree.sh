#!/usr/bin/env bash
# devkit-worktree — keep the engineer-local harness present inside git worktrees.
#
# install.sh gitignores .claude/ on purpose (ensure_project_gitignore), so it is
# not part of any tree — and `git worktree add` therefore produces a worktree
# with no harness at all: no hooks, no skills, no statusLine. Claude Code then
# falls back to whatever user-level statusline exists, so the loss looks like a
# cosmetic downgrade rather than a broken guardrail. The hooks are the real loss.
#
# Usage:
#   devkit-worktree.sh add <path> [<git worktree add args>...]
#   devkit-worktree.sh sync [<worktree-path>]   # default: the current worktree
#   devkit-worktree.sh status
set -uo pipefail

SELF="$(basename "$0")"

# .devkit/ holds per-worktree state (hook logs, skill artifacts) and must stay
# isolated; worktrees/ would recurse worktree state back into a worktree.
EXCLUDES=(--exclude 'worktrees/' --exclude '.devkit/')

die()  { printf '%s: %s\n' "$SELF" "$1" >&2; exit 1; }
note() { printf '%s\n' "$1"; }

usage() {
  cat >&2 <<EOF
Usage:
  $SELF add <path> [<git worktree add args>...]
  $SELF sync [<worktree-path>]
  $SELF status
EOF
  exit 2
}

# Absolute path to the main worktree — the one holding the real .git directory,
# and the only checkout guaranteed to have an installed harness.
main_worktree() {
  local repo="$1" common
  common="$(git -C "$repo" rev-parse --git-common-dir 2>/dev/null)" || return 1
  case "$common" in
    /*) ;;
    *)  common="$(cd "$repo" && cd "$common" 2>/dev/null && pwd -P)" || return 1 ;;
  esac
  dirname "$common"
}

# Copy the harness in. rsync when available; cp -R covers minimal environments.
copy_harness() {
  local src="$1" dest="$2"
  mkdir -p "$dest" || return 1
  if command -v rsync >/dev/null 2>&1; then
    rsync -a "${EXCLUDES[@]}" "$src/" "$dest/"
    return
  fi
  local entry base
  for entry in "$src"/* "$src"/.[!.]*; do
    [ -e "$entry" ] || continue
    base="$(basename "$entry")"
    case "$base" in
      worktrees|.devkit) continue ;;
    esac
    cp -R "$entry" "$dest/" || return 1
  done
}

sync_one() {
  local target="$1"
  [ -d "$target" ] || die "not a directory: $target"
  target="$(cd "$target" && pwd -P)"

  git -C "$target" rev-parse --git-dir >/dev/null 2>&1 \
    || die "not inside a git repository: $target"

  local main
  main="$(main_worktree "$target")" || die "cannot locate the main worktree for $target"

  if [ "$main" = "$target" ]; then
    note "$target is the main worktree — nothing to sync."
    return 0
  fi
  [ -d "$main/.claude" ] \
    || die "the main worktree has no harness to copy: $main/.claude is missing. Run install.sh there first."

  copy_harness "$main/.claude" "$target/.claude" \
    || die "failed to copy $main/.claude into $target/.claude"
  chmod +x "$target/.claude/hooks/"*.sh "$target/.claude/bin/"* 2>/dev/null || true

  note "Synced harness: $main/.claude -> $target/.claude"
}

# Every linked worktree, with whether it currently carries a harness.
status() {
  local repo="${PWD}" main
  main="$(main_worktree "$repo")" || die "not inside a git repository"

  local missing=0 stale=0 path
  while IFS= read -r line; do
    case "$line" in
      "worktree "*) path="${line#worktree }" ;;
      *) continue ;;
    esac
    local label="linked"
    [ "$path" = "$main" ] && label="main"
    # A worktree whose directory is gone is prunable, not harness-less — there is
    # nothing there to sync, so counting it as MISSING sends the wrong fix.
    if [ ! -d "$path" ]; then
      printf '  stale    %-8s %s\n' "$label" "$path"
      stale=$((stale + 1))
      continue
    fi
    if [ -d "$path/.claude" ]; then
      printf '  ok       %-8s %s\n' "$label" "$path"
    else
      printf '  MISSING  %-8s %s\n' "$label" "$path"
      [ "$label" = "linked" ] && missing=$((missing + 1))
    fi
  done < <(git -C "$repo" worktree list --porcelain 2>/dev/null)

  [ "$stale" -gt 0 ] && note "" && note "$stale worktree(s) no longer exist on disk — clear with: git worktree prune"

  if [ "$missing" -gt 0 ]; then
    note ""
    note "$missing worktree(s) have no harness — hooks and the devkit statusline are inactive there."
    note "Fix: $SELF sync <path>"
    return 1
  fi
  return 0
}

[ $# -ge 1 ] || usage

case "$1" in
  add)
    shift
    [ $# -ge 1 ] || usage
    wt_path="$1"; shift
    git worktree add "$wt_path" "$@" || die "git worktree add failed"
    sync_one "$wt_path"
    ;;
  sync)
    shift
    sync_one "${1:-$PWD}"
    ;;
  status)
    status
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    die "unknown subcommand: $1"
    ;;
esac
