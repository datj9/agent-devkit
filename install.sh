#!/bin/bash
# agent-devkit install script
# Usage: ./install.sh <language...> [/path/to/project] [--project <name>] [--pack <name>]... [--target claude|codex|deepseek|gemini|hermes] [--dry-run] [--beta]
#        ./install.sh --pet-only [/path/to/project]   (refresh the statusline pet only; default: current dir)
#
# Targets:
#   claude  (default) — .claude/ with rules, hooks, skills, agents, bin
#   codex             — AGENTS.md + .agents/skills + .codex/{rules,hooks,agents,bin}
#   deepseek (dsh)    — AGENTS.md + .agents/{skills,rules,hooks,agents,bin} + hooks.json
#   gemini            — .gemini/ with GEMINI.md (concatenated rules)
#   hermes            — .hermes/ with rules, workflows, agents, explicit workflow gates
#
# Project-specific skills (Claude and Codex targets):
#   --project <name>  layers harness/projects/<name>/skills/* on top of the common
#                     skills (project skills override common ones of the same name).
#                     Values: any directory name under harness/projects/.
#                     If omitted, auto-detected when the install dir's basename
#                     matches a harness/projects/<name>/ directory. Flag wins.
#
# Stack packs (all targets):
#   --pack <name>     adds harness/packs/<name>/ (stack-specific rules and review
#                     rules, e.g. react-antd, hasura, django-drf). Repeatable.
#                     Not installed by default; base language rules stay neutral.
#
# Statusline (Claude target):
#   DEVKIT_STATUSLINE=global  keep your user-level ~/.claude/settings.json statusLine:
#                             the devkit one is not installed, and a reinstall removes it.
#
# Multiple languages are supported for polyglot projects:
#   ./install.sh typescript python /path/to/project
#
# Examples:
#   ./install.sh typescript                          # Claude target, current dir
#   ./install.sh python /path/to/project             # Claude target, explicit path
#   ./install.sh typescript python                   # both languages, current dir
#   ./install.sh typescript --target codex            # Codex target, current dir
#   ./install.sh typescript --target deepseek         # DeepSeek Harness target, current dir
#   ./install.sh typescript --target hermes            # Hermes target, current dir
#   ./install.sh typescript python --target hermes --dry-run
#   ./install.sh typescript my-app --project my-app  # bootstrap + project skills

set -e

# ── Parse arguments ──────────────────────────────────────────────────────────

LANGUAGES=()
SUPPORTED_LANGUAGES="typescript python"
PROJECT="."
TARGET="claude"
DRY_RUN=false
INSTALL_BETA=0
PET_ONLY=false
PROJECT_SKILLS=""   # resolved harness/projects/<name> — via --project or auto-detect
PACKS=()            # harness/packs/<name> stack packs, via --pack (repeatable)

while [ $# -gt 0 ]; do
  case "$1" in
    --target)
      TARGET="${2:-}"
      shift 2
      ;;
    --project)
      PROJECT_SKILLS="${2:-}"
      shift 2
      ;;
    --pack)
      PACKS+=("${2:-}")
      shift 2
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --beta)
      INSTALL_BETA=1
      shift
      ;;
    --pet-only)
      PET_ONLY=true
      shift
      ;;
    --help|-h)
      echo "Usage: ./install.sh <language...> [/path/to/project] [--project <name>] [--target claude|codex|deepseek|gemini|hermes] [--dry-run] [--beta]"
      echo ""
      echo "Languages: typescript, python (can specify multiple)"
      echo "Targets:   claude (default), codex, deepseek (alias dsh), gemini, hermes"
      echo ""
      echo "Options:"
      echo "  --project <name>  Install project-specific skills from harness/projects/<name>/"
      echo "                    (any dir under harness/projects/). Auto-detected from"
      echo "                    the install dir's basename when omitted. Claude, Codex, and DeepSeek targets."
      echo "  --pack <name>     Add an optional stack pack from harness/packs/<name>/ (repeatable)."
      echo "                    Available: $(ls "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/harness/packs" 2>/dev/null | tr '\n' ' ')"
      echo "  --target <name>   Target tool (default: claude)"
      echo "  --dry-run         Preview what would be installed without writing"
      echo "  --beta            Also install skills marked status: beta"
      echo "  --pet-only        Only refresh the statusline pixel pet and its hooks (and pick one) in a repo"
      echo "                    that already has the devkit. No language needed; the project"
      echo "                    path defaults to the current directory."
      echo "  --help            Show this help"
      echo ""
      echo "Examples:"
      echo "  ./install.sh typescript                    # single language"
      echo "  ./install.sh typescript python              # polyglot project"
      echo "  ./install.sh typescript python --target codex"
      echo "  ./install.sh typescript --target deepseek   # DeepSeek Harness"
      echo "  ./install.sh typescript --target hermes     # Hermes Agent"
      echo "  ./install.sh typescript my-app --project my-app"
      echo "  ./install.sh --pet-only ~/code/my-app       # pet only, into my-app"
      echo "  cd ~/code/my-app && ~/agent-devkit/install.sh --pet-only   # pet only, current dir"
      exit 0
      ;;
    -*)
      echo "Unknown option: $1"
      exit 1
      ;;
    *)
      # Check if it's a known language or a project path
      if echo "$SUPPORTED_LANGUAGES" | grep -qw "$1"; then
        LANGUAGES+=("$1")
      elif [ -d "$1" ]; then
        PROJECT="$1"
      else
        echo "Unknown argument: $1 (not a supported language or existing directory)"
        echo "Supported languages: $SUPPORTED_LANGUAGES"
        exit 1
      fi
      shift
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ ${#LANGUAGES[@]} -eq 0 ] && [ "$PET_ONLY" = false ]; then
  echo "Usage: ./install.sh <language...> [/path/to/project] [--target claude|codex|deepseek|gemini|hermes] [--dry-run] [--beta]"
  echo "Languages: typescript, python"
  echo "Multiple languages supported: ./install.sh typescript python"
  echo "Supported targets: claude (default), codex, deepseek (alias dsh), gemini, hermes"
  exit 1
fi

[ "$TARGET" = "dsh" ] && TARGET="deepseek"

if [ "$PET_ONLY" = true ] && [ "$TARGET" != "claude" ]; then
  echo "--pet-only works with the claude target only (the pet lives in the Claude Code statusline)."
  exit 1
fi

if [ "$TARGET" != "claude" ] && [ "$TARGET" != "codex" ] && [ "$TARGET" != "deepseek" ] && [ "$TARGET" != "gemini" ] && [ "$TARGET" != "hermes" ]; then
  echo "Unknown target: $TARGET. Supported: claude, codex, deepseek (alias dsh), gemini, hermes"
  exit 1
fi

if [ ! -d "$PROJECT" ]; then
  echo "Project directory not found: $PROJECT"
  exit 1
fi

# ── Resolve project-specific skill set ────────────────────────────────────────
# Explicit --project wins; otherwise auto-detect from the install dir's basename.
if [ -z "$PROJECT_SKILLS" ]; then
  CANDIDATE="$(basename "$(cd "$PROJECT" && pwd)")"
  if [ -d "$SCRIPT_DIR/harness/projects/$CANDIDATE/skills" ]; then
    PROJECT_SKILLS="$CANDIDATE"
    echo "Auto-detected project skills: $PROJECT_SKILLS (dir basename matched harness/projects/$PROJECT_SKILLS/)"
  fi
fi

if [ -n "$PROJECT_SKILLS" ] && [ ! -d "$SCRIPT_DIR/harness/projects/$PROJECT_SKILLS/skills" ]; then
  echo "Unknown --project: $PROJECT_SKILLS (no harness/projects/$PROJECT_SKILLS/skills/ directory)"
  echo "Available projects: $(ls "$SCRIPT_DIR/harness/projects" 2>/dev/null | tr '\n' ' ')"
  exit 1
fi

for pack in ${PACKS[@]+"${PACKS[@]}"}; do
  if [ -z "$pack" ] || [ ! -d "$SCRIPT_DIR/harness/packs/$pack" ]; then
    echo "Unknown --pack: ${pack:-<empty>} (no harness/packs/${pack}/ directory)"
    echo "Available packs: $(ls "$SCRIPT_DIR/harness/packs" 2>/dev/null | tr '\n' ' ')"
    exit 1
  fi
done

LANG_LABEL=$(IFS='+'; echo "${LANGUAGES[*]}")

# ── Helpers ──────────────────────────────────────────────────────────────────

run_or_preview() {
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] $1"
  else
    eval "$2"
  fi
}

# Copy skill directories from SRC into DEST, honoring each skill's `status:`
# frontmatter: deprecated skills never ship, beta skills ship only with
# --beta (INSTALL_BETA=1). Dirs without a SKILL.md (e.g. _shared) copy as-is.
# A skill previously installed but now gated out (deprecated, or beta without
# --beta) is removed from DEST on reinstall — only DEST/$name where $name is
# a skill SRC still owns, never a repo-local skill the devkit didn't create.
copy_skills() {
  local src="$1"
  local dest="$2"
  local entry name skill_md status keeps_common

  for entry in "$src"/*; do
    [ -d "$entry" ] || continue
    name="$(basename "$entry")"
    skill_md="$entry/SKILL.md"

    # A project skill must never prune the same-named common skill just copied.
    keeps_common=0
    if [ "$src" != "$SCRIPT_DIR/harness/common/skills" ] && [ -d "$SCRIPT_DIR/harness/common/skills/$name" ]; then
      keeps_common=1
    fi

    if [ -f "$skill_md" ]; then
      # status sits under `metadata:` (or at top level in skills written before
      # that move) and only counts inside the first frontmatter block — a
      # `status:` in a body code block is not the skill's.
      status="$(awk '
        /^---[\r]?$/ { c++; if (c == 2) exit; next }
        c == 1 && /^status:/ { sub(/^status:[ \t]*/, ""); print; exit }
        c == 1 && /^[^ \t]/ { in_metadata = /^metadata:/ }
        c == 1 && in_metadata && /^[ \t]+status:/ { sub(/^[ \t]+status:[ \t]*/, ""); print; exit }
      ' "$skill_md")"
      status="$(printf '%s' "$status" | tr -d '\r' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"

      if [ "$status" = "deprecated" ]; then
        echo "  - skip $name (deprecated)"
        if [ "$keeps_common" = "0" ] && [ -d "$dest/$name" ]; then
          run_or_preview "rm -rf $(basename "$dest")/$name (deprecated)" "rm -rf \"$dest/$name\""
        fi
        continue
      fi
      if [ "$status" = "beta" ] && [ "${INSTALL_BETA:-0}" != "1" ]; then
        echo "  - skip $name (beta; use --beta)"
        if [ "$keeps_common" = "0" ] && [ -d "$dest/$name" ]; then
          run_or_preview "rm -rf $(basename "$dest")/$name (beta; use --beta)" "rm -rf \"$dest/$name\""
        fi
        continue
      fi
    fi

    # Replace rather than merge, so files removed upstream don't linger.
    if [ "$keeps_common" = "0" ] && [ -d "$dest/$name" ]; then
      run_or_preview "rm -rf $(basename "$dest")/$name (refresh)" "rm -rf \"$dest/$name\""
    fi
    run_or_preview "cp -r skills/$name -> $(basename "$dest")/$name" \
      "mkdir -p \"$dest\" && cp -r \"$entry\" \"$dest/\""
  done
}

# Persist the resolved project name into an installed devkit-plan.json. Hooks
# read it at runtime to key per-project behaviour off the install.
# Stack packs: copy harness/packs/<name>/rules/* to $1/packs/<name>/. The
# whole packs/ dir is devkit-managed, so it is replaced on every install.
copy_pack_rules() {
  local rules_dir="$1" pack
  run_or_preview "rm -rf $(basename "$(dirname "$rules_dir")")/rules/packs" "rm -rf \"$rules_dir/packs\""
  for pack in ${PACKS[@]+"${PACKS[@]}"}; do
    [ -d "$SCRIPT_DIR/harness/packs/$pack/rules" ] || continue
    echo "-> $pack pack rules..."
    run_or_preview "mkdir + cp harness/packs/$pack/rules/* -> rules/packs/$pack/" \
      "mkdir -p \"$rules_dir/packs/$pack\" && cp \"$SCRIPT_DIR/harness/packs/$pack/rules/\"* \"$rules_dir/packs/$pack/\""
  done
}

# Shared Python library (config loader + forge adapter) used by bin/, hooks/ and
# skill scripts. Lands beside bin/ so `<harness>/hooks/../lib` resolves.
copy_lib() {
  local dest_dir="$1"
  run_or_preview "rm -rf + cp -R lib -> $(basename "$dest_dir")/lib/" \
    "rm -rf \"$dest_dir/lib\" && mkdir -p \"$dest_dir/lib\" && cp -R \"$SCRIPT_DIR/harness/common/lib/\"* \"$dest_dir/lib/\" && find \"$dest_dir/lib\" -name __pycache__ -type d -prune -exec rm -rf {} +"
}

write_plan_project() {
  local plan="$1"
  [ -n "$PROJECT_SKILLS" ] || return 0
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] set \"project\": \"$PROJECT_SKILLS\" in $plan"
    return 0
  fi
  [ -f "$plan" ] || return 0
  if ! command -v jq >/dev/null 2>&1; then
    echo "   (jq not found — \"project\": \"$PROJECT_SKILLS\" marker not written)"
    return 0
  fi
  local merged
  merged=$(jq --arg project "$PROJECT_SKILLS" '.project = $project' "$plan") \
    && printf '%s\n' "$merged" > "$plan" \
    && echo "   (project marker: $PROJECT_SKILLS)"
}

# Print a rule's `paths:` frontmatter globs, comma-separated. Empty output
# means the rule has no scope and is always on.
rule_scope_globs() {
  awk '
    NR == 1 && !/^---[\r]?$/ { exit }
    NR > 1 && /^---[\r]?$/ { exit }
    /^paths:[ \t]*[^ \t\r]/ {
      print "WARN: " FILENAME ": write paths: as a list (  - \"glob\") — rule left always-on" > "/dev/stderr"
      exit
    }
    /^paths:/ { in_paths = 1; next }
    in_paths && /^[ \t]*-[ \t]/ {
      sub(/^[ \t]*-[ \t]*/, ""); gsub(/["\r]/, "")
      printf "%s`%s`", sep, $0; sep = ", "; next
    }
    { in_paths = 0 }
  ' "$1"
}

# Rules that once shipped in rules/ and now live in references/ (or were folded away).
RETIRED_RULES="ci-security-reports.md code-review.md code-review-standard.md design-principles.md
paradigms.md skill-authoring.md spec-quality.md team-context.md worktree.md"

# Remove the rule files devkit installs (current and retired) from $1, leaving anything
# else — a target whose rules/ dir the user may also write to keeps their files.
remove_devkit_rules() {
  local rules_dir="$1" rule lang
  [ -d "$rules_dir" ] || return 0
  for rule in "$SCRIPT_DIR/harness/common/rules/"*.md; do
    rm -f "$rules_dir/$(basename "$rule")"
  done
  for rule in $RETIRED_RULES; do
    rm -f "$rules_dir/$rule"
  done
  for lang in "${LANGUAGES[@]}"; do
    rm -rf "$rules_dir/$lang"
  done
  rm -rf "$rules_dir/packs"
}

# Language rules link to common rules/references by their source-tree path
# (../../common/...), which does not exist once installed under rules/<lang>/.
rewrite_language_rule_links() {
  local rules_dir="$1"
  [ "$DRY_RUN" = true ] && return 0
  find "$rules_dir" -mindepth 2 -name '*.md' -print0 | \
    xargs -0 perl -pi -e '
      s{\.\./\.\./common/rules/}{../}g;
      s{\.\./\.\./common/references/}{../../references/}g;
    '
}

# Codex splits the install: skills under .agents/skills, everything else under
# .codex — so relative links between the two trees need repointing.
codex_rewrite_cross_tree_links() {
  local dest="$1" skills_dest="$2"
  [ -d "$skills_dest" ] && find "$skills_dest" -name '*.md' -print0 | \
    xargs -0 perl -pi -e 's{\]\(\.\./\.\./(references|rules)/}{](../../../.codex/$1/}g'
  find "$dest/references" "$dest/rules" "$dest/agents" \( -name '*.md' -o -name '*.toml' \) -print0 | \
    xargs -0 perl -pi -e 's{\]\(\.\./skills/}{](../../.agents/skills/}g'
}

# List installed rules for an AGENTS.md. Codex and dsh ignore `paths:`
# frontmatter, so a path-scoped rule carries its globs in the listing.
print_installed_rules() {
  local rule globs
  find "$1" -name '*.md' | sort | while IFS= read -r rule; do
    globs="$(rule_scope_globs "$rule")"
    if [ -n "$globs" ]; then
      echo "- \`${rule#"$PROJECT/"}\` — only when editing files matching $globs"
    else
      echo "- \`${rule#"$PROJECT/"}\`"
    fi
  done
}

REFERENCE_TABLE_MARKER="<!-- devkit:reference-table -->"

# One table row per harness/common/references/*.md, built from its
# `description:` frontmatter and pointed at $1/references/ (e.g. .codex).
print_reference_rows() {
  local reference description
  for reference in "$SCRIPT_DIR/harness/common/references/"*.md; do
    [ -f "$reference" ] || continue
    description="$(awk '
      NR == 1 && !/^---[\r]?$/ { exit }
      NR > 1 && /^---[\r]?$/ { exit }
      /^description:/ { sub(/^description:[ \t]*/, ""); sub(/\r$/, ""); print; exit }
    ' "$reference")"
    echo "| \`$1/references/$(basename "$reference")\` | $description |"
  done
}

print_reference_table() {
  echo "| File | What it covers, and when to read it |"
  echo "|---|---|"
  print_reference_rows "$1"
}

# Copy harness/common/CLAUDE.md to $1 with the reference table rendered in.
write_claude_md() {
  local line pack f bn globs
  while IFS= read -r line || [ -n "$line" ]; do
    if [ "$line" = "$REFERENCE_TABLE_MARKER" ]; then
      print_reference_table .claude
    else
      printf '%s\n' "$line"
    fi
  done < "$SCRIPT_DIR/harness/common/CLAUDE.md" > "$1"
  # Always-on stack-pack rules are inlined here, as they are in GEMINI.md / AGENTS.md.
  for pack in ${PACKS[@]+"${PACKS[@]}"}; do
    for f in "$SCRIPT_DIR/harness/packs/$pack/rules/"*.md; do
      [ -f "$f" ] || continue
      globs="$(rule_scope_globs "$f")"
      [ -z "$globs" ] || continue
      bn="$(basename "$f")"
      {
        echo ""
        echo "<!-- $pack pack: $bn -->"
        inline_rule "$f" ".claude/rules/packs/$pack" ".claude"
        echo ""
      } >> "$1"
    done
  done
}

# Print the reference table as a titled markdown section for an AGENTS.md.
print_reference_section() {
  echo "## On-demand References"
  echo ""
  echo "Not loaded up front. Before the matching work, open the file and follow it."
  echo ""
  print_reference_table "$1"
  echo ""
}

# Print a rule for a bundle file. Its relative links are written for where the
# rule is installed ($2), so repoint them at where the bundle lives ($3).
inline_rule() {
  SOURCE_DIR="$2" BUNDLE_DIR="$3" perl -pe '
    s{\.\./\.\./common/rules/}{../}g;
    s{\.\./\.\./common/references/}{../../references/}g;
    s{\]\((?![a-z][a-z0-9+.-]*:|/|#)([^)#\s]+\.md)}{"](" . relocate($1)}ge;
    sub relocate {
      my @target;
      for my $part (split m{/}, "$ENV{SOURCE_DIR}/$_[0]") {
        next if $part eq "" || $part eq ".";
        if ($part eq "..") { pop @target } else { push @target, $part }
      }
      my @bundle = grep { $_ ne "" && $_ ne "." } split m{/}, $ENV{BUNDLE_DIR};
      while (@bundle && @target && $bundle[0] eq $target[0]) { shift @bundle; shift @target }
      return join "/", ("..") x @bundle, @target;
    }
  ' "$1"
}

# Rule bundle for Gemini/Hermes, which have neither `paths:` scoping nor skills.
# Always-on rules are inlined; path-scoped rules and the references become
# an index the agent opens on demand. $1 is the install dir
# (e.g. .gemini) that holds rules/<lang>/ and references/; $2 is the directory
# the bundle file is written to.
build_rules_bundle() {
  local install_dir="$1" bundle_dir="$2"
  local common_dir="$SCRIPT_DIR/harness/common/rules"
  local -a overridden_basenames=()
  local -a index_rows=()
  local f bn globs

  # Only an always-on language rule replaces the common one of the same name.
  for lang in "${LANGUAGES[@]}"; do
    local lang_dir="$SCRIPT_DIR/harness/$lang/rules"
    if [ -d "$lang_dir" ]; then
      for f in "$lang_dir"/*.md; do
        [ -f "$f" ] || continue
        [ -z "$(rule_scope_globs "$f")" ] || continue
        overridden_basenames+=("$(basename "$f")")
      done
    fi
  done

  # Emit common rules (skip those overridden by language-specific)
  for f in "$common_dir"/*.md; do
    [ -f "$f" ] || continue
    bn="$(basename "$f")"
    local is_overridden=false
    for ob in "${overridden_basenames[@]}"; do
      [ "$bn" = "$ob" ] && is_overridden=true && break
    done
    echo ""
    if [ "$is_overridden" = true ]; then
      echo "<!-- common/$bn — overridden by language-specific versions below -->"
    fi
    inline_rule "$f" "$install_dir/rules" "$bundle_dir"
    echo ""
  done

  # Emit always-on language rules with headers; index the path-scoped ones
  for lang in "${LANGUAGES[@]}"; do
    local lang_dir="$SCRIPT_DIR/harness/$lang/rules"
    [ -d "$lang_dir" ] || continue
    for f in "$lang_dir"/*.md; do
      [ -f "$f" ] || continue
      bn="$(basename "$f")"
      globs="$(rule_scope_globs "$f")"
      if [ -n "$globs" ]; then
        index_rows+=("| \`$install_dir/rules/$lang/$bn\` | editing files matching $globs |")
        continue
      fi
      echo ""
      echo "<!-- $lang-specific: $bn -->"
      inline_rule "$f" "$install_dir/rules/$lang" "$bundle_dir"
      echo ""
    done
  done

  # Stack-pack rules: inline the always-on ones, index the path-scoped ones.
  for pack in ${PACKS[@]+"${PACKS[@]}"}; do
    for f in "$SCRIPT_DIR/harness/packs/$pack/rules/"*.md; do
      [ -f "$f" ] || continue
      bn="$(basename "$f")"
      globs="$(rule_scope_globs "$f")"
      if [ -n "$globs" ]; then
        index_rows+=("| \`$install_dir/rules/packs/$pack/$bn\` | editing files matching $globs |")
        continue
      fi
      echo ""
      echo "<!-- $pack pack: $bn -->"
      inline_rule "$f" "$install_dir/rules/packs/$pack" "$bundle_dir"
      echo ""
    done
  done

  while IFS= read -r row; do
    index_rows+=("$row")
  done < <(print_reference_rows "$install_dir")

  echo ""
  echo "## Rule index"
  echo ""
  echo "These files are not inlined above. Before the matching work, open the file"
  echo "and follow it as if it were part of this document."
  echo ""
  echo "| File | Read when |"
  echo "|---|---|"
  local row
  for row in "${index_rows[@]}"; do
    echo "$row"
  done
}

write_codex_agents_md() {
  local output="$1"
  {
    echo "# agent-devkit Engineering Harness"
    echo ""
    echo "You are an AI pair programmer for an engineer. Build secure,"
    echo "well-tested software that follows the team's engineering standards."
    echo ""
    echo "Languages in this project: $LANG_LABEL"
    echo ""
    echo "## Rules"
    echo ""
    echo "Load and follow relevant rule files under \`.codex/rules/\`. Every common rule applies."
    echo "Language-specific rules under \`.codex/rules/<language>/\` override common rules where they conflict."
    echo ""
    echo "## Quality Gates"
    echo ""
    echo "1. Security first: check the security baseline controls in \`.codex/rules/security.md\` before completing work touching auth, PII, or external data."
    echo "2. Test coverage: new code requires tests; follow \`.codex/rules/testing.md\`."
    echo "3. Code review: use the \`\$review\` skill before marking a feature complete."
    echo "4. Git discipline: follow \`.codex/rules/git-workflow.md\`."
    echo ""
    echo "## Codex Surfaces"
    echo ""
    echo "- Skills live in \`.agents/skills/\`; invoke them as \`\$feature\`, \`\$bugfix\`, \`\$review\`, \`\$audit\`, \`\$git-workflow\`, etc."
    echo "- Custom subagents live in \`.codex/agents/*.toml\`; spawn them only when the user or a workflow explicitly asks for subagents."
    echo "- Hooks live in \`.codex/hooks.json\`; review and trust them with \`/hooks\` when Codex asks."
    echo "- Devkit scripts live in \`.codex/bin/\`; if a copied skill references \`AGENT_DEVKIT_ROOT\`, default it to \`\$(git rev-parse --show-toplevel)/.codex\`."
    echo ""
    echo "## Available Workflow Skills"
    echo ""
    echo "- \`\$feature\` — plan -> code -> test -> review -> security."
    echo "- \`\$bugfix\` — diagnose -> code -> test -> review."
    echo "- \`\$review\` — code review with security escalation."
    echo "- \`\$audit\` — security baseline audit and dependency CVE scan."
    echo "- \`\$diagnose\` — disciplined debugging loop."
    echo "- \`\$git-workflow\` — branch, commit, and MR workflow."
    echo ""
    print_reference_section .codex
    echo "## Installed Rule Files"
    print_installed_rules "$PROJECT/.codex/rules"
  } > "$output"
}

# Convert the Claude Code hook settings into a standalone hooks.json for a
# target that reads the same dialect from its own harness directory:
#   $1 output path, $2 harness dir name (.codex / .agents),
#   $3 comma-separated supported events or "-" for all, $4.. source settings files.
write_bridge_hooks_json() {
  local output="$1"
  local harness_dir="$2"
  local supported="$3"
  shift 3
  python3 - "$output" "$harness_dir" "$supported" "$@" <<'PY'
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

output = Path(sys.argv[1])
harness_dir = sys.argv[2]
supported = sys.argv[3]
supported_events = None if supported == "-" else {e for e in supported.split(",") if e}
sources = [Path(p) for p in sys.argv[4:]]

merged = {"hooks": {}}
skipped_events = []
# The pet lives in the Claude Code statusline, which other targets do not have.
CLAUDE_ONLY_HOOK = "/hooks/pet-event.sh"


def without_claude_only(groups: list) -> list:
    kept = []
    for group in groups:
        hooks = [hook for hook in group.get("hooks", []) if CLAUDE_ONLY_HOOK not in str(hook.get("command", ""))]
        if hooks:
            kept.append({**group, "hooks": hooks})
    return kept


for source in sources:
    if not source.is_file():
        continue
    data = json.loads(source.read_text())
    for event, all_groups in data.get("hooks", {}).items():
        groups = without_claude_only(all_groups)
        if not groups:
            continue
        if supported_events is not None and event not in supported_events:
            if event not in skipped_events:
                skipped_events.append(event)
            continue
        merged["hooks"].setdefault(event, []).extend(groups)


def script_from(command: str) -> str | None:
    match = re.search(r"\.claude/hooks/([^\"' $]+)", command)
    if match:
        return match.group(1)
    match = re.search(r"run-hook\.cmd\\?\"?\s+([A-Za-z0-9_.-]+)", command)
    if match:
        return match.group(1)
    return None


def rewrite_group(group: dict) -> dict:
    for hook in group.get("hooks", []):
        command = hook.get("command")
        if not isinstance(command, str):
            continue
        script = script_from(command)
        if script is None:
            continue
        hook["command"] = (
            "sh -c 'ROOT=$(git rev-parse --show-toplevel 2>/dev/null || pwd); "
            f"export CLAUDE_PROJECT_DIR=\"$ROOT\" CLAUDE_PLUGIN_ROOT=\"$ROOT/{harness_dir}\" "
            f"HOOK_LOG_FILE=\"$ROOT/{harness_dir}/.devkit/hook-log.jsonl\"; "
            f"exec \"$ROOT/{harness_dir}/hooks/{script}\"'"
        )
        hook.pop("async", None)
    return group


for groups in merged["hooks"].values():
    for group in groups:
        rewrite_group(group)

output.write_text(json.dumps(merged, indent=2) + "\n")
if skipped_events:
    print(f"   (skipped unsupported hook events: {', '.join(sorted(skipped_events))})")
PY
}

write_codex_agent_toml() {
  local source_dir="$1"
  local output_dir="$2"
  python3 - "$source_dir" "$output_dir" <<'PY'
import re
import sys
from pathlib import Path

source_dir = Path(sys.argv[1])
output_dir = Path(sys.argv[2])
output_dir.mkdir(parents=True, exist_ok=True)


def parse_agent(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text()
    metadata: dict[str, str] = {}
    body = text
    if text.startswith("---\n"):
        _, frontmatter, body = text.split("---\n", 2)
        for line in frontmatter.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip().strip('"')
    return metadata, body.strip()


def toml_string(value: str) -> str:
    escaped = value.replace('"""', '\"\"\"')
    return f'"""{escaped}\n"""'


for source in sorted(source_dir.glob("*.md")):
    metadata, body = parse_agent(source)
    name = metadata.get("name") or source.stem
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        raise SystemExit(f"Invalid agent name in {source}: {name}")
    description = metadata.get("description") or f"agent-devkit {name} agent."
    output = output_dir / f"{name}.toml"
    output.write_text(
        f'name = "{name}"\n'
        f'description = "{description.replace(chr(34), chr(92) + chr(34))}"\n'
        f'developer_instructions = {toml_string(body)}\n'
    )
PY
}

codex_rewrite_installed_markdown() {
  local root="$1"
  [ -d "$root" ] || return 0
  find "$root" -type f \( -name '*.md' -o -name '*.toml' -o -name '*.sh' \) -print0 | \
    xargs -0 perl -0pi -e '
      s/\$\{CLAUDE_PLUGIN_ROOT\}/\$\{AGENT_DEVKIT_ROOT:-\$\(git rev-parse --show-toplevel 2>\/dev\/null\)\/.codex\}/g;
      s/\.\/\.claude\/bin/.\/.codex\/bin/g;
      s/\.claude\/devkit-plan\.json/.codex\/devkit-plan.json/g;
      s/\.claude\/rules/.codex\/rules/g;
      s/\.claude\/references/.codex\/references/g;
      s/\.claude\/hooks/.codex\/hooks/g;
      s/\.claude\/bin/.codex\/bin/g;
      s/from agents\/([A-Za-z0-9_.-]+)\.md/from .codex\/agents\/$1.toml/g;
      s/Agent type: ([A-Za-z0-9_.-]+) \(from \.codex\/agents\/([A-Za-z0-9_.-]+)\.toml\)/Custom agent: $1 (from .codex\/agents\/$2.toml)/g;
    '
}

write_codex_skill_metadata() {
  local skills_dir="$1"
  [ -d "$skills_dir" ] || return 0
  find "$skills_dir" -name SKILL.md -print0 | while IFS= read -r -d '' skill_file; do
    if grep -q '^disable-model-invocation: *true' "$skill_file"; then
      local skill_dir
      skill_dir="$(dirname "$skill_file")"
      mkdir -p "$skill_dir/agents"
      cat > "$skill_dir/agents/openai.yaml" <<'YAML'
policy:
  allow_implicit_invocation: false
YAML
    fi
  done
}

write_deepseek_agents_md() {
  local output="$1"
  {
    echo "# agent-devkit Engineering Harness"
    echo ""
    echo "You are an AI pair programmer for an engineer. Build secure,"
    echo "well-tested software that follows the team's engineering standards."
    echo ""
    echo "Languages in this project: $LANG_LABEL"
    echo ""
    echo "## Rules"
    echo ""
    echo "Load and follow relevant rule files under \`.agents/rules/\`. Every common rule applies."
    echo "Language-specific rules under \`.agents/rules/<language>/\` override common rules where they conflict."
    echo "Start with \`.agents/rules/deepseek-harness.md\` — it maps every harness surface to how dsh loads it."
    echo ""
    echo "## Quality Gates"
    echo ""
    echo "1. Security first: check the security baseline controls in \`.agents/rules/security.md\` before completing work touching auth, PII, or external data."
    echo "2. Test coverage: new code requires tests; follow \`.agents/rules/testing.md\`."
    echo "3. Code review: run the \`/review\` skill before marking a feature complete."
    echo "4. Git discipline: follow \`.agents/rules/git-workflow.md\`."
    echo ""
    echo "## DeepSeek Harness Surfaces"
    echo ""
    echo "- Skills live in \`.agents/skills/<name>/SKILL.md\`; run them as \`/feature\`, \`/bugfix\`, \`/review\`, \`/audit\`, \`/git-workflow\`, or call the \`skill\` tool with that name."
    echo "- Rules live in \`.agents/rules/\`; dsh does not auto-load them, so read the ones this task touches."
    echo "- Agent personas live in \`.agents/agents/*.md\`; read one and follow it when a skill asks for that role. dsh has no markdown subagent discovery."
    echo "- Hooks live in \`.agents/hooks/\` and are wired through \`.agents/hooks.json\`. They fire only once \`.agents/hooks.cordis.yml\` is composed into the repo's cordis config — until then the guard rails are off."
    echo "- Devkit scripts live in \`.agents/bin/\`; if a skill references \`AGENT_DEVKIT_ROOT\`, default it to \`\$(git rev-parse --show-toplevel)/.agents\`."
    echo ""
    echo "## Available Workflow Skills"
    echo ""
    echo "- \`/feature\` — plan -> code -> test -> review -> security."
    echo "- \`/bugfix\` — diagnose -> code -> test -> review."
    echo "- \`/review\` — code review with security escalation."
    echo "- \`/audit\` — security baseline audit and dependency CVE scan."
    echo "- \`/diagnose\` — disciplined debugging loop."
    echo "- \`/git-workflow\` — branch, commit, and MR workflow."
    echo ""
    print_reference_section .agents
    echo "## Installed Rule Files"
    print_installed_rules "$PROJECT/.agents/rules"
  } > "$output"
}

# Repoint project-local Claude paths at the .agents harness. Hooks ship both an
# extensionless and a .sh copy, so this walks every installed file rather than a
# name glob. User-level paths (~/.claude/devkit-identity.json, ~/.claude/projects,
# ~/.claude/settings.json) are deliberately left alone — they are shared with a
# Claude Code install on the same machine.
deepseek_rewrite_installed_paths() {
  local root="$1"
  [ -d "$root" ] || return 0
  find "$root" -type f ! -name '*.pyc' -print0 | \
    xargs -0 perl -0pi -e '
      # Park the shared user-level paths, repoint everything else, put them back.
      s/\.claude\/(devkit-identity\.json|projects|settings)/\x01$1/g;
      s/\$\{CLAUDE_PLUGIN_ROOT\}/\$\{AGENT_DEVKIT_ROOT:-\$\(git rev-parse --show-toplevel 2>\/dev\/null\)\/.agents\}/g;
      s/\.claude(?![-\w])/.agents/g;
      s/\x01/.claude\//g;
    '
}

# dsh drops a skill whose frontmatter is unparsable or whose name is not
# kebab-case, with only a log warning — fail the install instead of shipping a
# skill catalog with silent holes.
validate_deepseek_skills() {
  python3 "$SCRIPT_DIR/scripts/validate-dsh-skills.py" "$1"
}

# ── Target: Claude Code ─────────────────────────────────────────────────────

# Keep the harness engineer-local: a committed .claude/ is wiped by checking out a
# branch without those commits. See README "Statusline ... disappears after switching branches".
ensure_project_gitignore() {
  local gitignore="$PROJECT/.gitignore"
  local entries=(".claude/" ".devkit/")

  echo "-> .gitignore (keep harness engineer-local, survives branch switches)..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] ensure $gitignore ignores ${entries[*]}"
  else
    local added=()
    local entry
    for entry in "${entries[@]}"; do
      if [ -f "$gitignore" ] && grep -qxF "$entry" "$gitignore"; then
        continue
      fi
      added+=("$entry")
    done
    if [ "${#added[@]}" -gt 0 ]; then
      # Ensure a trailing newline before appending so we never join onto a line.
      if [ -f "$gitignore" ] && [ -n "$(tail -c1 "$gitignore" 2>/dev/null)" ]; then
        printf '\n' >> "$gitignore"
      fi
      {
        printf '# agent-devkit: engineer-local harness (installed per checkout, not committed)\n'
        printf '%s\n' "${added[@]}"
      } >> "$gitignore"
      echo "   (added: ${added[*]})"
    else
      echo "   (already ignored)"
    fi
  fi

  # .gitignore doesn't untrack committed files — warn with the one-time fix, never auto-run it.
  if git -C "$PROJECT" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
     && git -C "$PROJECT" ls-files --error-unmatch .claude >/dev/null 2>&1; then
    echo ""
    echo "WARNING: .claude/ is already tracked by git in this project."
    echo "  .gitignore does not untrack already-committed files, so switching to a"
    echo "  branch that lacks these commits (e.g. 'git checkout main') will delete the"
    echo "  harness and break your statusline. Run this once to untrack it:"
    echo ""
    echo "    git rm -r --cached --ignore-unmatch .claude .devkit && git commit -m \"chore: untrack engineer-local devkit harness\""
    echo ""
  fi
}

# Provision the harness into worktrees that predate the hook. A worktree whose
# directory is gone is prunable, not harness-less — there is nothing to sync.
heal_bare_worktrees() {
  local healed=0 worktree_path line
  while IFS= read -r line; do
    case "$line" in "worktree "*) worktree_path="${line#worktree }" ;; *) continue ;; esac
    [ -d "$worktree_path" ] || continue
    [ -d "$worktree_path/.claude" ] && continue
    if "$PROJECT/.claude/bin/devkit-worktree.sh" sync "$worktree_path" >/dev/null 2>&1; then
      healed=$((healed + 1))
    fi
  done < <(git -C "$PROJECT" worktree list --porcelain 2>/dev/null)
  [ "$healed" -gt 0 ] && echo "   (provisioned $healed pre-existing worktree(s))"
  return 0
}

# Call devkit-post-checkout from the top of a hook another tool owns. Top, not
# bottom: pre-commit's generated hook ends in `exec`, so a line appended after it
# is dead code and the worktree stays bare with no sign anything was skipped.
chain_into_hook() {
  local hook="$1" tmp offset=0
  head -n 1 "$hook" 2>/dev/null | grep -q '^#!' && offset=1
  tmp="$(mktemp)" || return 1
  {
    [ "$offset" -eq 1 ] && head -n 1 "$hook"
    cat <<'CHAIN'

# DEVKIT-CHAIN-V1 — provision the gitignored .claude/ harness into new worktrees.
# Must run before the body below: a hook ending in `exec` never reaches anything
# appended after it. Re-run agent-devkit install.sh if the tool that owns this
# file regenerates it and drops these lines.
if [ -x "$(dirname "$0")/devkit-post-checkout" ]; then
  "$(dirname "$0")/devkit-post-checkout" "$@" || true
fi
CHAIN
    tail -n "+$((offset + 1))" "$hook"
  } > "$tmp" || { rm -f "$tmp"; return 1; }
  cat "$tmp" > "$hook" || { rm -f "$tmp"; return 1; }   # truncate in place: keeps mode
  rm -f "$tmp"
}

# Auto-provision the harness into new worktrees. git runs post-checkout after
# `git worktree add` with cwd set to the new worktree — the one moment we can
# populate the gitignored .claude/ before any session opens there.
install_git_hooks() {
  git -C "$PROJECT" rev-parse --is-inside-work-tree >/dev/null 2>&1 || return 0

  echo "-> git post-checkout hook (auto-provision new worktrees)..."

  local hooks_rel hooks_dir
  hooks_rel="$(git -C "$PROJECT" rev-parse --git-path hooks 2>/dev/null)" || return 0
  case "$hooks_rel" in
    /*) hooks_dir="$hooks_rel" ;;
    *)  hooks_dir="$PROJECT/$hooks_rel" ;;
  esac

  # `--git-path hooks` honours core.hooksPath, so a hook manager (husky) points us
  # at a git-TRACKED directory. Writing there would create a committable diff that
  # runs for every teammate and in CI — skip and fall back to the helper.
  if git -C "$PROJECT" ls-files --error-unmatch "$hooks_rel" >/dev/null 2>&1; then
    echo "   (skipped: $hooks_rel is git-tracked — a hook manager owns it)"
    echo "    Worktrees will not self-provision here. Create them with:"
    echo "      .claude/bin/devkit-worktree.sh add <path> -b <branch>"
    return 0
  fi

  local target="$hooks_dir/post-checkout"
  local marker="DEVKIT-POST-CHECKOUT-V1"
  local chain_marker="DEVKIT-CHAIN-V1"

  # Another tool already owns post-checkout (pre-commit generates one). The dir is
  # untracked, so we may write here — install our logic beside it and chain it in.
  if [ -f "$target" ] && ! grep -q "$marker" "$target" 2>/dev/null; then
    if [ "$DRY_RUN" = true ]; then
      echo "  [dry-run] chain devkit-post-checkout into existing $hooks_rel/post-checkout"
      return 0
    fi
    cp "$SCRIPT_DIR/harness/common/hooks/post-checkout" "$hooks_dir/devkit-post-checkout"
    chmod +x "$hooks_dir/devkit-post-checkout"
    if grep -q "$chain_marker" "$target" 2>/dev/null; then
      echo "   ($hooks_rel/devkit-post-checkout refreshed — chain already in place)"
    elif chain_into_hook "$target"; then
      echo "   (chained into $hooks_rel/post-checkout — another tool owns it)"
      echo "    Re-run install.sh if that tool regenerates the hook and drops the chain."
    else
      echo "   (skipped: could not chain into $hooks_rel/post-checkout)"
      echo "    Create worktrees with: .claude/bin/devkit-worktree.sh add <path> -b <branch>"
      return 0
    fi
    heal_bare_worktrees
    return 0
  fi

  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] install post-checkout -> $hooks_rel/"
    return 0
  fi

  mkdir -p "$hooks_dir"
  cp "$SCRIPT_DIR/harness/common/hooks/post-checkout" "$target"
  chmod +x "$target"
  echo "   ($hooks_rel/post-checkout installed)"

  heal_bare_worktrees
  return 0
}

# Swap the pet's hook entries in a settings.json for the devkit's, leaving every other hook as it is.
#   $1 project settings.json, $2 devkit settings.json
merge_pet_hooks() {
  python3 - "$1" "$2" <<'PY'
import json
import os
import sys
from pathlib import Path

PET_HOOK = "/hooks/pet-event.sh"
project_path, devkit_path = Path(sys.argv[1]), Path(sys.argv[2])


def split_groups(groups: list, want_pet: bool) -> list:
    kept = []
    for group in groups:
        hooks = [hook for hook in group.get("hooks", []) if (PET_HOOK in str(hook.get("command", ""))) == want_pet]
        if hooks:
            kept.append({**group, "hooks": hooks})
    return kept


settings = json.loads(project_path.read_text()) if project_path.is_file() else {}
hooks = {event: split_groups(groups, want_pet=False) for event, groups in settings.get("hooks", {}).items()}
for event, groups in json.loads(devkit_path.read_text()).get("hooks", {}).items():
    pet_groups = split_groups(groups, want_pet=True)
    if pet_groups:
        hooks[event] = hooks.get(event, []) + pet_groups
merged = {**settings, "hooks": {event: groups for event, groups in hooks.items() if groups}}
temporary = project_path.with_suffix(".json.tmp")
temporary.write_text(json.dumps(merged, indent=2) + "\n")
os.replace(temporary, project_path)
PY
}

# --pet-only: refresh just the statusline pet and its hooks in a repo that already has the
# devkit, then ask which pet to show. Rules, skills and every other hook are left as they are.
install_pet_only() {
  local project_dir claude_dir plan
  project_dir="$(cd "$PROJECT" && pwd)"
  claude_dir="$project_dir/.claude"
  plan="$claude_dir/devkit-plan.json"
  if [ ! -f "$claude_dir/bin/devkit-usage.py" ]; then
    echo "No devkit statusline in $project_dir — the pet needs it."
    echo "Run a full install first: ./install.sh <language> $project_dir"
    exit 1
  fi
  echo "Updating the statusline pet in $claude_dir/"
  # .claude/pets is where pets lived before statusline/; removing it migrates older installs.
  run_or_preview "rm -rf + cp statusline/pets/*.json -> .claude/statusline/pets/" \
    "rm -rf \"$claude_dir/pets\" \"$claude_dir/statusline\" && mkdir -p \"$claude_dir/statusline/pets\" && cp \"$SCRIPT_DIR/statusline/pets/\"*.json \"$claude_dir/statusline/pets/\""
  run_or_preview "cp devkit-pet.py devkit-statusline.sh devkit-statusline-pet.sh -> .claude/bin/" \
    "for script in devkit-pet.py devkit-statusline.sh devkit-statusline-pet.sh; do cp \"$SCRIPT_DIR/harness/common/bin/\$script\" \"$claude_dir/bin/\" && chmod +x \"$claude_dir/bin/\$script\" || exit 1; done"
  run_or_preview "cp pet-event.sh -> .claude/hooks/" \
    "mkdir -p \"$claude_dir/hooks\" && cp \"$SCRIPT_DIR/harness/common/hooks/pet-event.sh\" \"$claude_dir/hooks/\" && chmod +x \"$claude_dir/hooks/pet-event.sh\""
  if ! cmp -s "$claude_dir/bin/devkit-usage.py" "$SCRIPT_DIR/harness/common/bin/devkit-usage.py"; then
    echo "   Note: the rest of .claude/bin is older than this devkit checkout — run a full install: ./install.sh <language> $project_dir"
  fi
  [ "$DRY_RUN" = true ] && { echo "  [dry-run] merge the pet hooks into .claude/settings.json"; return 0; }
  if command -v python3 >/dev/null 2>&1; then
    merge_pet_hooks "$claude_dir/settings.json" "$SCRIPT_DIR/harness/common/settings.json" \
      || echo "   (pet hooks not merged into settings.json — the pet still works, without reacting to tools)"
  else
    echo "   python3 not found: pet hooks not merged into settings.json"
  fi
  if [ -t 0 ] && [ -t 1 ] && command -v python3 >/dev/null 2>&1; then
    echo ""
    python3 "$claude_dir/bin/devkit-pet.py" pick --plan "$plan" --typing-mod "$SCRIPT_DIR/statusline/pet-typing-mod" || echo "   (pet picker skipped)"
  else
    echo "   Pick or change the pet: .claude/bin/devkit-pet.py pick --plan .claude/devkit-plan.json"
  fi
  echo "Done. Open a new Claude Code session in $project_dir to see it."
}

# Onboarding: ask once, in an interactive terminal, which statusline pet the engineer wants.
# The choice lands in .claude/devkit-plan.json, which reinstalls keep, so it is never re-asked.
offer_pet_pick() {
  local plan="$1" current
  [ "$DRY_RUN" = true ] && return 0
  command -v python3 >/dev/null 2>&1 || return 0
  current="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("statusline_pet", ""))' "$plan" 2>/dev/null)"
  [ -n "$current" ] && return 0
  if [ -t 0 ] && [ -t 1 ]; then
    echo ""
    python3 "$PROJECT/.claude/bin/devkit-pet.py" pick --plan "$plan" --ask-first --typing-mod "$SCRIPT_DIR/statusline/pet-typing-mod" || echo "   (pet picker skipped — run it later, see below)"
  else
    echo "   Pick a statusline pet any time: .claude/bin/devkit-pet.py pick --plan .claude/devkit-plan.json"
  fi
}

install_claude() {
  echo "Installing agent-devkit ($LANG_LABEL) into $PROJECT/.claude/"

  # Clean fully-managed directories (safe to replace entirely)
  run_or_preview "rm -rf .claude/{rules,references,hooks,agents,bin,statusline,pets}" \
    "rm -rf \"$PROJECT/.claude/rules\" \"$PROJECT/.claude/references\" \"$PROJECT/.claude/hooks\" \"$PROJECT/.claude/agents\" \"$PROJECT/.claude/bin\" \"$PROJECT/.claude/statusline\" \"$PROJECT/.claude/pets\""
  run_or_preview "mkdir -p .claude/{rules,references,hooks,skills}" \
    "mkdir -p \"$PROJECT/.claude/rules\" \"$PROJECT/.claude/references\" \"$PROJECT/.claude/hooks\" \"$PROJECT/.claude/skills\""

  echo "-> On-demand references..."
  run_or_preview "cp harness/common/references/* -> .claude/references/" \
    "cp \"$SCRIPT_DIR/harness/common/references/\"* \"$PROJECT/.claude/references/\""

  echo "-> Common rules..."
  run_or_preview "cp harness/common/rules/* -> .claude/rules/" \
    "cp \"$SCRIPT_DIR/harness/common/rules/\"* \"$PROJECT/.claude/rules/\""

  # Install language-specific rules into subdirectories so multiple languages
  # don't overwrite each other (e.g. rules/typescript/security.md vs rules/python/security.md)
  for lang in "${LANGUAGES[@]}"; do
    if [ -d "$SCRIPT_DIR/harness/$lang/rules" ]; then
      echo "-> $lang rules..."
      run_or_preview "mkdir + cp harness/$lang/rules/* -> .claude/rules/$lang/" \
        "mkdir -p \"$PROJECT/.claude/rules/$lang\" && cp \"$SCRIPT_DIR/harness/$lang/rules/\"* \"$PROJECT/.claude/rules/$lang/\""
    fi
  done
  copy_pack_rules "$PROJECT/.claude/rules"
  rewrite_language_rule_links "$PROJECT/.claude/rules"

  echo "-> CLAUDE.md and settings.json..."
  run_or_preview "render CLAUDE.md (+ reference table) -> .claude/" \
    "write_claude_md \"$PROJECT/.claude/CLAUDE.md\""
  run_or_preview "cp settings.json -> .claude/" \
    "cp \"$SCRIPT_DIR/harness/common/settings.json\" \"$PROJECT/.claude/settings.json\""

  echo "-> settings.local.json (statusline — engineer-local override)..."
  LOCAL_SETTINGS="$PROJECT/.claude/settings.local.json"
  if [ -n "${DEVKIT_STATUSLINE:-}" ] && [ "$DEVKIT_STATUSLINE" != "global" ]; then
    echo "   WARN: DEVKIT_STATUSLINE=$DEVKIT_STATUSLINE is not recognised (only 'global'); installing the devkit statusLine" >&2
  fi
  if [ "$DRY_RUN" = true ]; then
    if [ "${DEVKIT_STATUSLINE:-}" = "global" ]; then
      echo "  [dry-run] DEVKIT_STATUSLINE=global: keep user-level statusLine, remove a devkit one from settings.local.json"
    else
      echo "  [dry-run] merge or copy settings.local.json"
    fi
  elif [ "${DEVKIT_STATUSLINE:-}" = "global" ]; then
    echo "   DEVKIT_STATUSLINE=global: keeping your user-level statusLine"
    if [ -f "$LOCAL_SETTINGS" ] && command -v jq >/dev/null 2>&1; then
      # Only the devkit statusLine is removed; a custom one stays.
      STRIPPED=$(jq 'if ((.statusLine.command // "") | contains("devkit-statusline.sh")) then del(.statusLine) else . end' "$LOCAL_SETTINGS")
      printf '%s\n' "$STRIPPED" > "$LOCAL_SETTINGS"
    elif [ -f "$LOCAL_SETTINGS" ] && grep -q 'devkit-statusline.sh' "$LOCAL_SETTINGS"; then
      echo "   WARN: jq not found, so the devkit statusLine in $LOCAL_SETTINGS was left in place and still wins." >&2
      echo "         Install jq and re-run, or delete \"statusLine\" from that file by hand." >&2
    fi
  elif [ -f "$LOCAL_SETTINGS" ] && command -v jq >/dev/null 2>&1; then
    TEMPLATE="$SCRIPT_DIR/harness/common/settings.local.json"
    MERGED=$(jq -s '.[0] * .[1]' "$LOCAL_SETTINGS" "$TEMPLATE")
    printf '%s\n' "$MERGED" > "$LOCAL_SETTINGS"
    echo "   (merged statusLine into existing settings.local.json)"
  else
    cp "$SCRIPT_DIR/harness/common/settings.local.json" "$LOCAL_SETTINGS"
  fi

  echo "-> devkit-plan.json (statusline budgets and git workflow config)..."
  PLAN="$PROJECT/.claude/devkit-plan.json"
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] merge or copy devkit-plan.json"
  elif [ ! -f "$PLAN" ]; then
    cp "$SCRIPT_DIR/harness/common/devkit-plan.json" "$PLAN"
  elif command -v jq >/dev/null 2>&1; then
    # Template first, existing second: existing wins, so budgets and ticket format
    # survive — but keys added by a later devkit version still reach old installs,
    # which otherwise never see a new config block.
    MERGED=$(jq -s '.[0] * .[1]' "$SCRIPT_DIR/harness/common/devkit-plan.json" "$PLAN") \
      && printf '%s\n' "$MERGED" > "$PLAN" \
      && echo "   (merged new keys — your budgets and git_workflow settings kept)"
  else
    echo "   (kept existing — edit to adjust session/weekly budgets or git_workflow ticket format)"
  fi
  write_plan_project "$PLAN"

  echo "-> Hooks..."
  run_or_preview "cp hooks/*.sh -> .claude/hooks/" \
    "cp \"$SCRIPT_DIR/harness/common/hooks/\"*.sh \"$PROJECT/.claude/hooks/\" && chmod +x \"$PROJECT/.claude/hooks/\"*.sh"

  # Install language-specific hooks for each language
  for lang in "${LANGUAGES[@]}"; do
    if [ -d "$SCRIPT_DIR/harness/$lang/hooks" ]; then
      echo "-> $lang hooks..."
      # Copy language-specific hook scripts
      for src in "$SCRIPT_DIR/harness/$lang/hooks/"*.sh; do
        [ -f "$src" ] || continue
        run_or_preview "cp $(basename "$src") -> .claude/hooks/" \
          "cp \"$src\" \"$PROJECT/.claude/hooks/\" && chmod +x \"$PROJECT/.claude/hooks/$(basename "$src")\""
      done
      # Merge hooks-extend.json into settings.json (appends hook entries)
      EXTEND="$SCRIPT_DIR/harness/$lang/hooks/hooks-extend.json"
      if [ -f "$EXTEND" ] && command -v jq >/dev/null 2>&1; then
        run_or_preview "merge $lang hook entries into settings.json" \
          "jq -s '.[0].hooks as \$base | .[1].hooks as \$ext |
            .[0] | .hooks = (\$base | to_entries | map(
              .key as \$k | .value as \$v |
              if (\$ext | has(\$k)) then .value = \$v + \$ext[\$k] else . end
            ) | from_entries)
          ' \"$PROJECT/.claude/settings.json\" \"$EXTEND\" > \"$PROJECT/.claude/settings.json.tmp\" && mv \"$PROJECT/.claude/settings.json.tmp\" \"$PROJECT/.claude/settings.json\""
      fi
    fi
  done

  echo "-> Skills..."
  copy_skills "$SCRIPT_DIR/harness/common/skills" "$PROJECT/.claude/skills"

  # Project-specific skills layer on top of common (same-name dirs override —
  # last write wins, which is the intended precedence).
  if [ -n "$PROJECT_SKILLS" ]; then
    echo "-> Project skills ($PROJECT_SKILLS)..."
    copy_skills "$SCRIPT_DIR/harness/projects/$PROJECT_SKILLS/skills" "$PROJECT/.claude/skills"
  fi

  echo "-> Agents..."
  run_or_preview "mkdir + cp agents/* -> .claude/agents/" \
    "mkdir -p \"$PROJECT/.claude/agents\" && cp \"$SCRIPT_DIR/harness/common/agents/\"* \"$PROJECT/.claude/agents/\""

  echo "-> Bin..."
  run_or_preview "mkdir + cp bin/* -> .claude/bin/" \
    "mkdir -p \"$PROJECT/.claude/bin\" && for src in \"$SCRIPT_DIR/harness/common/bin/\"*; do [ -f \"\$src\" ] || continue; cp \"\$src\" \"$PROJECT/.claude/bin/\"; done && chmod +x \"$PROJECT/.claude/bin/\"*"
  copy_lib "$PROJECT/.claude"

  echo "-> Statusline pets..."
  run_or_preview "mkdir + cp statusline/pets/*.json -> .claude/statusline/pets/" \
    "mkdir -p \"$PROJECT/.claude/statusline/pets\" && cp \"$SCRIPT_DIR/statusline/pets/\"*.json \"$PROJECT/.claude/statusline/pets/\""
  offer_pet_pick "$PLAN"

  ensure_project_gitignore
  install_git_hooks

  if [ "$DRY_RUN" = false ]; then
    echo ""
    echo "Done! agent-devkit installed in $PROJECT/.claude/"
    echo ""
    echo "Rules:"
    find "$PROJECT/.claude/rules/" -name '*.md' | sort | sed "s|$PROJECT/.claude/rules/||" | sed 's/^/  /'
    echo ""
    echo "Skills:"
    ls "$PROJECT/.claude/skills/" | sed 's/^/  /'
    if [ -n "$PROJECT_SKILLS" ]; then
      echo "  (includes $PROJECT_SKILLS project skills:"
      for _proj_skill in "$SCRIPT_DIR/harness/projects/$PROJECT_SKILLS/skills/"*; do
        [ -d "$_proj_skill" ] || continue
        _proj_skill_name="$(basename "$_proj_skill")"
        [ -d "$PROJECT/.claude/skills/$_proj_skill_name" ] || continue
        echo "    $_proj_skill_name"
      done
      echo "  )"
    fi
    echo ""
    echo "Agents:"
    ls "$PROJECT/.claude/agents/" | sed 's/^/  /'
    echo ""
    echo "Bin:"
    ls "$PROJECT/.claude/bin/" | sed 's/^/  /'
    echo ""
    echo "Open Claude Code in $PROJECT — hooks fire automatically."
  else
    echo ""
    echo "[dry-run] No files written."
  fi
}

# ── Target: OpenAI Codex CLI ────────────────────────────────────────────────

install_codex() {
  local dest="$PROJECT/.codex"
  local skills_dest="$PROJECT/.agents/skills"
  echo "Installing agent-devkit ($LANG_LABEL) for Codex into $PROJECT/"
  echo ""
  echo "Codex surfaces: root AGENTS.md, .agents/skills, .codex/rules, .codex/hooks.json, .codex/agents."
  echo ""

  run_or_preview "rm -rf .codex/{rules,references,hooks,agents,bin} .agents/skills" \
    "rm -rf \"$dest/rules\" \"$dest/references\" \"$dest/hooks\" \"$dest/agents\" \"$dest/bin\" \"$skills_dest\""
  run_or_preview "mkdir -p .codex/{rules,references,hooks,agents,bin} .agents/skills" \
    "mkdir -p \"$dest/rules\" \"$dest/references\" \"$dest/hooks\" \"$dest/agents\" \"$dest/bin\" \"$skills_dest\""

  echo "-> On-demand references..."
  run_or_preview "cp harness/common/references/* -> .codex/references/" \
    "cp \"$SCRIPT_DIR/harness/common/references/\"* \"$dest/references/\""

  echo "-> Common rules..."
  run_or_preview "cp harness/common/rules/* -> .codex/rules/" \
    "cp \"$SCRIPT_DIR/harness/common/rules/\"* \"$dest/rules/\""

  for lang in "${LANGUAGES[@]}"; do
    if [ -d "$SCRIPT_DIR/harness/$lang/rules" ]; then
      echo "-> $lang rules..."
      run_or_preview "mkdir + cp harness/$lang/rules/* -> .codex/rules/$lang/" \
        "mkdir -p \"$dest/rules/$lang\" && cp \"$SCRIPT_DIR/harness/$lang/rules/\"* \"$dest/rules/$lang/\""
    fi
  done
  copy_pack_rules "$dest/rules"
  rewrite_language_rule_links "$dest/rules"

  echo "-> Skills..."
  copy_skills "$SCRIPT_DIR/harness/common/skills" "$skills_dest"

  if [ -n "$PROJECT_SKILLS" ]; then
    echo "-> Project skills ($PROJECT_SKILLS)..."
    copy_skills "$SCRIPT_DIR/harness/projects/$PROJECT_SKILLS/skills" "$skills_dest"
  fi

  echo "-> Codex custom agents..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] convert agents/*.md -> .codex/agents/*.toml"
  else
    write_codex_agent_toml "$SCRIPT_DIR/harness/common/agents" "$dest/agents"
  fi

  echo "-> Bin..."
  run_or_preview "cp bin/* -> .codex/bin/" \
    "for src in \"$SCRIPT_DIR/harness/common/bin/\"*; do [ -f \"\$src\" ] || continue; cp \"\$src\" \"$dest/bin/\"; done && chmod +x \"$dest/bin/\"*"
  copy_lib "$dest"

  echo "-> devkit-plan.json..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] merge or copy devkit-plan.json"
  elif [ ! -f "$dest/devkit-plan.json" ]; then
    cp "$SCRIPT_DIR/harness/common/devkit-plan.json" "$dest/devkit-plan.json"
  elif command -v jq >/dev/null 2>&1; then
    # Existing second so it wins — see the .claude branch for why we merge at all.
    MERGED=$(jq -s '.[0] * .[1]' "$SCRIPT_DIR/harness/common/devkit-plan.json" "$dest/devkit-plan.json") \
      && printf '%s\n' "$MERGED" > "$dest/devkit-plan.json" \
      && echo "   (merged new keys — your existing settings kept)"
  else
    echo "   (kept existing — edit to adjust workflow config)"
  fi
  write_plan_project "$dest/devkit-plan.json"

  echo "-> Hooks..."
  run_or_preview "cp hooks/* -> .codex/hooks/" \
    "for src in \"$SCRIPT_DIR/harness/common/hooks/\"*; do [ -f \"\$src\" ] || continue; cp \"\$src\" \"$dest/hooks/\"; done && chmod +x \"$dest/hooks/\"*"

  for lang in "${LANGUAGES[@]}"; do
    if [ -d "$SCRIPT_DIR/harness/$lang/hooks" ]; then
      echo "-> $lang hooks..."
      for src in "$SCRIPT_DIR/harness/$lang/hooks/"*.sh; do
        [ -f "$src" ] || continue
        run_or_preview "cp $(basename "$src") -> .codex/hooks/" \
          "cp \"$src\" \"$dest/hooks/\" && chmod +x \"$dest/hooks/$(basename "$src")\""
      done
    fi
  done

  echo "-> hooks.json..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] convert Claude hook settings -> .codex/hooks.json"
  else
    local -a hook_sources=("$SCRIPT_DIR/harness/common/settings.json")
    for lang in "${LANGUAGES[@]}"; do
      local extend="$SCRIPT_DIR/harness/$lang/hooks/hooks-extend.json"
      [ -f "$extend" ] && hook_sources+=("$extend")
    done
    write_bridge_hooks_json "$dest/hooks.json" ".codex" "-" "${hook_sources[@]}"
  fi

  if [ "$DRY_RUN" = false ]; then
    codex_rewrite_cross_tree_links "$dest" "$skills_dest"
    codex_rewrite_installed_markdown "$dest"
    codex_rewrite_installed_markdown "$skills_dest"
    write_codex_skill_metadata "$skills_dest"
  fi

  echo "-> AGENTS.md..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] write Codex project instructions -> AGENTS.md"
  else
    if [ -f "$PROJECT/AGENTS.md" ] && ! grep -q "agent-devkit Engineering Harness" "$PROJECT/AGENTS.md"; then
      local backup="$PROJECT/AGENTS.md.bak.$(date +%Y%m%d%H%M%S)"
      cp "$PROJECT/AGENTS.md" "$backup"
      echo "   (backed up existing AGENTS.md to $(basename "$backup"))"
    fi
    write_codex_agents_md "$PROJECT/AGENTS.md"
  fi

  echo ""
  if [ "$DRY_RUN" = false ]; then
    echo "Done! agent-devkit installed for Codex."
    echo ""
    echo "Files:"
    echo "  AGENTS.md"
    find "$dest" -type f | sort | sed "s|$PROJECT/||" | sed 's/^/  /'
    find "$skills_dest" -maxdepth 2 -name SKILL.md | sort | sed "s|$PROJECT/||" | sed 's/^/  /'
    echo ""
    echo "Open Codex in $PROJECT. If prompted, run /hooks to review and trust project hooks."
  else
    echo "[dry-run] No files written."
  fi
}

# ── Target: DeepSeek Harness (dsh) ──────────────────────────────────────────

install_deepseek() {
  local dest="$PROJECT/.agents"
  local skills_dest="$dest/skills"
  echo "Installing agent-devkit ($LANG_LABEL) for DeepSeek Harness into $PROJECT/"
  echo ""
  echo "dsh surfaces: root AGENTS.md, .agents/skills, .agents/rules, .agents/hooks.json, .agents/agents."
  echo ""

  run_or_preview "rm -rf .agents/{skills,rules,references,hooks,agents,bin}" \
    "rm -rf \"$skills_dest\" \"$dest/rules\" \"$dest/references\" \"$dest/hooks\" \"$dest/agents\" \"$dest/bin\""
  run_or_preview "mkdir -p .agents/{skills,rules,references,hooks,agents,bin}" \
    "mkdir -p \"$skills_dest\" \"$dest/rules\" \"$dest/references\" \"$dest/hooks\" \"$dest/agents\" \"$dest/bin\""

  echo "-> On-demand references..."
  run_or_preview "cp harness/common/references/* -> .agents/references/" \
    "cp \"$SCRIPT_DIR/harness/common/references/\"* \"$dest/references/\""

  echo "-> Common rules..."
  run_or_preview "cp harness/common/rules/* -> .agents/rules/" \
    "cp \"$SCRIPT_DIR/harness/common/rules/\"* \"$dest/rules/\""

  echo "-> DeepSeek Harness rules..."
  run_or_preview "cp harness/deepseek/rules/* -> .agents/rules/" \
    "cp \"$SCRIPT_DIR/harness/deepseek/rules/\"* \"$dest/rules/\""

  for lang in "${LANGUAGES[@]}"; do
    if [ -d "$SCRIPT_DIR/harness/$lang/rules" ]; then
      echo "-> $lang rules..."
      run_or_preview "mkdir + cp harness/$lang/rules/* -> .agents/rules/$lang/" \
        "mkdir -p \"$dest/rules/$lang\" && cp \"$SCRIPT_DIR/harness/$lang/rules/\"* \"$dest/rules/$lang/\""
    fi
  done
  copy_pack_rules "$dest/rules"
  rewrite_language_rule_links "$dest/rules"

  echo "-> Skills..."
  copy_skills "$SCRIPT_DIR/harness/common/skills" "$skills_dest"

  if [ -n "$PROJECT_SKILLS" ]; then
    echo "-> Project skills ($PROJECT_SKILLS)..."
    copy_skills "$SCRIPT_DIR/harness/projects/$PROJECT_SKILLS/skills" "$skills_dest"
  fi

  echo "-> Agent personas..."
  run_or_preview "cp harness/common/agents/*.md -> .agents/agents/" \
    "cp \"$SCRIPT_DIR/harness/common/agents/\"*.md \"$dest/agents/\""

  echo "-> Bin..."
  run_or_preview "cp bin/* -> .agents/bin/" \
    "for src in \"$SCRIPT_DIR/harness/common/bin/\"*; do [ -f \"\$src\" ] || continue; cp \"\$src\" \"$dest/bin/\"; done && chmod +x \"$dest/bin/\"*"
  copy_lib "$dest"

  echo "-> devkit-plan.json..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] merge or copy devkit-plan.json"
  elif [ ! -f "$dest/devkit-plan.json" ]; then
    cp "$SCRIPT_DIR/harness/common/devkit-plan.json" "$dest/devkit-plan.json"
  elif command -v jq >/dev/null 2>&1; then
    # Existing second so it wins — see the .claude branch for why we merge at all.
    MERGED=$(jq -s '.[0] * .[1]' "$SCRIPT_DIR/harness/common/devkit-plan.json" "$dest/devkit-plan.json") \
      && printf '%s\n' "$MERGED" > "$dest/devkit-plan.json" \
      && echo "   (merged new keys — your existing settings kept)"
  else
    echo "   (kept existing — edit to adjust workflow config)"
  fi
  write_plan_project "$dest/devkit-plan.json"

  echo "-> Hooks..."
  run_or_preview "cp hooks/* -> .agents/hooks/" \
    "for src in \"$SCRIPT_DIR/harness/common/hooks/\"*; do [ -f \"\$src\" ] || continue; cp \"\$src\" \"$dest/hooks/\"; done && chmod +x \"$dest/hooks/\"*"

  for lang in "${LANGUAGES[@]}"; do
    if [ -d "$SCRIPT_DIR/harness/$lang/hooks" ]; then
      echo "-> $lang hooks..."
      for src in "$SCRIPT_DIR/harness/$lang/hooks/"*.sh; do
        [ -f "$src" ] || continue
        run_or_preview "cp $(basename "$src") -> .agents/hooks/" \
          "cp \"$src\" \"$dest/hooks/\" && chmod +x \"$dest/hooks/$(basename "$src")\""
      done
    fi
  done

  echo "-> hooks.json..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] convert Claude hook settings -> .agents/hooks.json"
  else
    local -a hook_sources=("$SCRIPT_DIR/harness/common/settings.json")
    for lang in "${LANGUAGES[@]}"; do
      local extend="$SCRIPT_DIR/harness/$lang/hooks/hooks-extend.json"
      [ -f "$extend" ] && hook_sources+=("$extend")
    done
    # Events the dsh-hooks-claude-code bridge maps; anything else would never fire.
    write_bridge_hooks_json "$dest/hooks.json" ".agents" \
      "SessionStart,UserPromptSubmit,PreToolUse,PostToolUse,Stop,SubagentStart,SubagentStop" \
      "${hook_sources[@]}"
  fi

  echo "-> hooks.cordis.yml..."
  run_or_preview "cp harness/deepseek/hooks.cordis.yml -> .agents/hooks.cordis.yml" \
    "cp \"$SCRIPT_DIR/harness/deepseek/hooks.cordis.yml\" \"$dest/hooks.cordis.yml\""

  if [ "$DRY_RUN" = false ]; then
    deepseek_rewrite_installed_paths "$dest"
    validate_deepseek_skills "$skills_dest"
  fi

  echo "-> AGENTS.md..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] write dsh project instructions -> AGENTS.md"
  else
    if [ -f "$PROJECT/AGENTS.md" ] && ! grep -q "agent-devkit Engineering Harness" "$PROJECT/AGENTS.md"; then
      local backup="$PROJECT/AGENTS.md.bak.$(date +%Y%m%d%H%M%S)"
      cp "$PROJECT/AGENTS.md" "$backup"
      echo "   (backed up existing AGENTS.md to $(basename "$backup"))"
    fi
    write_deepseek_agents_md "$PROJECT/AGENTS.md"
  fi

  echo ""
  if [ "$DRY_RUN" = false ]; then
    echo "Done! agent-devkit installed for DeepSeek Harness."
    echo ""
    echo "Files:"
    echo "  AGENTS.md"
    find "$dest" -maxdepth 1 -type f | sort | sed "s|$PROJECT/||" | sed 's/^/  /'
    find "$dest/rules" "$dest/agents" "$dest/hooks" "$dest/bin" -type f | sort | sed "s|$PROJECT/||" | sed 's/^/  /'
    find "$skills_dest" -maxdepth 2 -name SKILL.md | sort | sed "s|$PROJECT/||" | sed 's/^/  /'
    echo ""
    echo "Next: add .agents/hooks.cordis.yml's plugin entry to this repo's cordis composition,"
    echo "      then run dsh from the repository root. Without it the hooks never fire."
  else
    echo "[dry-run] No files written."
  fi
}

# ── Target: Google Gemini CLI ───────────────────────────────────────────────

install_gemini() {
  local dest="$PROJECT/.gemini"
  echo "Installing agent-devkit ($LANG_LABEL) into $dest/"
  echo ""
  echo "Note: Gemini CLI supports GEMINI.md for instructions only."
  echo "      Hooks, skills, and agents are Claude Code features — skipped."
  echo ""

  # .gemini/rules and .gemini/skills can hold the user's own files: remove only what devkit installs.
  run_or_preview "rm -rf .gemini/{references,skills/_shared} + devkit rule files" \
    "rm -rf \"$dest/references\" \"$dest/skills/_shared\" && remove_devkit_rules \"$dest/rules\""
  run_or_preview "mkdir -p .gemini/{rules,references,skills/_shared}" \
    "mkdir -p \"$dest/rules\" \"$dest/references\" \"$dest/skills/_shared\""

  # GEMINI.md inlines or indexes these; installed so its links and the index resolve.
  echo "-> Rules, references and shared docs..."
  run_or_preview "cp harness/common/rules/* -> .gemini/rules/" \
    "cp \"$SCRIPT_DIR/harness/common/rules/\"* \"$dest/rules/\""
  run_or_preview "cp skills/_shared/* -> .gemini/skills/_shared/" \
    "cp \"$SCRIPT_DIR/harness/common/skills/_shared/\"* \"$dest/skills/_shared/\""
  for lang in "${LANGUAGES[@]}"; do
    if [ -d "$SCRIPT_DIR/harness/$lang/rules" ]; then
      run_or_preview "mkdir + cp harness/$lang/rules/* -> .gemini/rules/$lang/" \
        "mkdir -p \"$dest/rules/$lang\" && cp \"$SCRIPT_DIR/harness/$lang/rules/\"* \"$dest/rules/$lang/\""
    fi
  done
  copy_pack_rules "$dest/rules"
  rewrite_language_rule_links "$dest/rules"
  run_or_preview "cp harness/common/references/* -> .gemini/references/" \
    "cp \"$SCRIPT_DIR/harness/common/references/\"* \"$dest/references/\""

  echo "-> Building GEMINI.md from harness rules..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] concatenate rules -> .gemini/GEMINI.md"
  else
    {
      echo "# Engineering Guidelines"
      echo ""
      echo "You are an AI pair programmer for an engineer. Follow these rules"
      echo "when writing, reviewing, or modifying code in this repository."
      echo ""
      echo "Languages in this project: $LANG_LABEL"
      echo ""
      echo "---"
      build_rules_bundle .gemini .gemini
    } > "$dest/GEMINI.md"
  fi

  echo ""
  if [ "$DRY_RUN" = false ]; then
    echo "Done! GEMINI.md written to $dest/"
    echo "  $(wc -l < "$dest/GEMINI.md") lines"
  else
    echo "[dry-run] No files written."
  fi
}

# ── Target: Hermes Agent ────────────────────────────────────────────────────────

install_hermes() {
  local dest="$PROJECT/.hermes"
  echo "Installing agent-devkit ($LANG_LABEL) into $dest/"
  echo ""
  echo "Note: Hermes Agent uses explicit workflow gates for hooks."
  echo "      Hooks run scripts in .hermes/hooks/ before commit/push events."
  echo ""

  run_or_preview "rm -rf .hermes/references + retired rule files" \
    "rm -rf \"$dest/references\" && remove_devkit_rules \"$dest/rules\""
  run_or_preview "mkdir -p .hermes/{rules,references,workflows,agents,hooks,bin}" \
    "mkdir -p \"$dest/rules\" \"$dest/references\" \"$dest/workflows\" \"$dest/agents\" \"$dest/hooks\" \"$dest/bin\""

  echo "-> Common rules..."
  run_or_preview "cp harness/common/rules/* -> .hermes/rules/" \
    "cp \"$SCRIPT_DIR/harness/common/rules/\"* \"$dest/rules/\""

  # Install language-specific rules into subdirectories
  for lang in "${LANGUAGES[@]}"; do
    if [ -d "$SCRIPT_DIR/harness/$lang/rules" ]; then
      echo "-> $lang rules..."
      run_or_preview "mkdir + cp harness/$lang/rules/* -> .hermes/rules/$lang/" \
        "mkdir -p \"$dest/rules/$lang\" && cp \"$SCRIPT_DIR/harness/$lang/rules/\"* \"$dest/rules/$lang/\""
    fi
  done
  copy_pack_rules "$dest/rules"
  rewrite_language_rule_links "$dest/rules"

  echo "-> On-demand references (indexed from AGENTS.md)..."
  run_or_preview "cp harness/common/references/* -> .hermes/references/" \
    "cp \"$SCRIPT_DIR/harness/common/references/\"* \"$dest/references/\""
  run_or_preview "cp skills/_shared/* -> .hermes/skills/_shared/" \
    "mkdir -p \"$dest/skills/_shared\" && cp \"$SCRIPT_DIR/harness/common/skills/_shared/\"* \"$dest/skills/_shared/\""

  echo "-> AGENTS.md (root-level instruction file for Hermes)..."
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] concatenate rules -> AGENTS.md"
  else
    {
      echo "# Engineering Guidelines"
      echo ""
      echo "You are an AI assistant for an engineer. Follow these rules"
      echo "when writing, reviewing, or modifying code in this repository."
      echo ""
      echo "Languages in this project: $LANG_LABEL"
      echo ""
      echo "---"
      echo ""
      echo "## Workflow Gates"
      echo ""
      echo "Hermes Agent uses explicit workflow gates instead of automatic Git hooks."
      echo "Before committing or pushing, run the workflow gate scripts:"
      echo ""
      echo '```bash'
      echo "# Before commit: run pre-commit gate"
      echo ".hermes/hooks/pre-commit.sh"
      echo ""
      echo "# Before push: run pre-push gate"
      echo ".hermes/hooks/pre-push.sh"
      echo '```'
      echo ""
      echo "## Available Workflows"
      echo ""
      echo "Workflows are defined in .hermes/workflows/ and can be invoked via"
      echo "Hermes delegate_task or direct script execution."
      echo ""
      echo "---"
      build_rules_bundle .hermes .
    } > "$PROJECT/AGENTS.md"
  fi

  echo "-> Workflow scripts..."
  # Copy common bin scripts as workflow helpers
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] mkdir + cp bin/* -> .hermes/bin/"
  else
    for src in "$SCRIPT_DIR/harness/common/bin/"*; do
      [ -f "$src" ] && cp "$src" "$dest/bin/"
    done
    chmod +x "$dest/bin/"*
  fi
  copy_lib "$dest"

  # Create workflow gate scripts
  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] create .hermes/hooks/{pre-commit,pre-push}.sh"
  else
    # Pre-commit hook script
    cat > "$dest/hooks/pre-commit.sh" << 'HOOKEOF'
#!/bin/bash
# Hermes Agent pre-commit workflow gate
# Run this before committing to enforce team standards

set -e

echo "=== Hermes Pre-Commit Gate ==="

# Check branch name format
BRANCH=$(git symbolic-ref --short HEAD 2>/dev/null || echo "")
if [ -n "$BRANCH" ]; then
  if ! echo "$BRANCH" | grep -qE '^(feat|fix|chore|docs|test|refactor)/[A-Z]+-[0-9]+'; then
    echo "WARNING: Branch name should follow format: feat/PROJ-123, fix/PROJ-456"
    echo "Branch: $BRANCH"
    # Not blocking, just warning
  fi
fi

# Check for secrets (basic patterns)
echo "Scanning for hardcoded secrets..."
if git diff --cached --name-only | xargs grep -l -E '(api_key|password|secret|token).*=' 2>/dev/null | grep -v '.md$' | grep -v 'test' > /dev/null; then
  echo "ERROR: Possible hardcoded secrets detected in staged files"
  echo "Review files before committing"
  exit 1
fi

echo "Pre-commit gate passed!"
HOOKEOF
    chmod +x "$dest/hooks/pre-commit.sh"

    # Pre-push hook script
    cat > "$dest/hooks/pre-push.sh" << 'HOOKEOF'
#!/bin/bash
# Hermes Agent pre-push workflow gate
# Run this before pushing to enforce team standards

set -e

echo "=== Hermes Pre-Push Gate ==="

# Check protected branches
PROTECTED_BRANCHES="$(python3 "$(dirname "$0")/../lib/devkit_config.py" lines protected_branches 2>/dev/null | tr '\n' ' ')"; [ -n "$PROTECTED_BRANCHES" ] || PROTECTED_BRANCHES="main master"
CURRENT_BRANCH=$(git symbolic-ref --short HEAD 2>/dev/null || echo "")

for prot in $PROTECTED_BRANCHES; do
  if [ "$CURRENT_BRANCH" = "$prot" ]; then
    echo "ERROR: Direct push to protected branch '$prot' is not allowed"
    echo "Push blocked. Create a feature branch instead."
    exit 1
  fi
done

# Check for force push
if [ "$1" = "--force" ] || [ "$1" = "-f" ]; then
  echo "ERROR: Force push detected"
  echo "Force push is not allowed in this repository"
  exit 1
fi

echo "Pre-push gate passed!"
HOOKEOF
    chmod +x "$dest/hooks/pre-push.sh"
  fi

  echo "-> Hermes agent configurations..."
  run_or_preview "mkdir + cp agents/* -> .hermes/agents/" \
    "mkdir -p \"$dest/agents\" && cp \"$SCRIPT_DIR/harness/common/agents/\"* \"$dest/agents/\""

  echo ""
  if [ "$DRY_RUN" = false ]; then
    echo "Done! agent-devkit installed in $dest/"
    echo ""
    echo "Files:"
    find "$dest/" -type f | sort | sed "s|$dest/||" | sed 's/^/  /'
    echo ""
    echo "To use workflow gates before commit/push:"
    echo "  .hermes/hooks/pre-commit.sh"
    echo "  .hermes/hooks/pre-push.sh"
  else
    echo "[dry-run] No files written."
  fi
}

# Review rule packs for open-code-review (`ocr`), used by /review and /audit to
# resolve a per-file checklist deterministically. Agent-neutral, so this runs for
# every install target. Unlike .claude/, the pack is meant to be COMMITTED: the
# standard only holds if every engineer and CI resolve the same rules, and a
# gitignored copy silently drifts with whichever devkit version was installed.
install_review_rule_pack() {
  local dest="$PROJECT/.opencodereview"
  local common="$SCRIPT_DIR/harness/common/opencodereview"

  echo "-> Review rule pack (.opencodereview/)..."

  # Language packs first, common last: rules are first-match-wins in declaration
  # order, so specific globs must precede the broad fallbacks.
  local packs=()
  local lang pack
  # Stack packs before language packs: they are the most specific layer.
  for pack in ${PACKS[@]+"${PACKS[@]}"}; do
    [ -f "$SCRIPT_DIR/harness/packs/$pack/opencodereview/rule.json" ] \
      && packs+=("$SCRIPT_DIR/harness/packs/$pack/opencodereview/rule.json")
  done
  for lang in "${LANGUAGES[@]}"; do
    [ -f "$SCRIPT_DIR/harness/$lang/opencodereview/rule.json" ] \
      && packs+=("$SCRIPT_DIR/harness/$lang/opencodereview/rule.json")
  done
  packs+=("$common/rule.json")

  if [ "$DRY_RUN" = true ]; then
    echo "  [dry-run] merge ${#packs[@]} pack(s) -> $dest/rule.json"
    echo "  [dry-run] cp security-rule.json -> $dest/"
    return 0
  fi

  mkdir -p "$dest"

  if command -v jq >/dev/null 2>&1; then
    jq -s --arg note "GENERATED by agent-devkit install.sh — do not hand-edit. Edit harness/*/opencodereview/rule.json (or harness/packs/*/opencodereview/rule.json) in the devkit and reinstall. Commit this file: the review standard only holds if every engineer and CI resolve the same rules." \
      '{ _comment: $note,
         include: (map(.include // []) | add | unique),
         exclude: (map(.exclude // []) | add | unique),
         rules:   (map(.rules // []) | add) }' \
      "${packs[@]}" > "$dest/rule.json"
    echo "   (merged: ${#packs[@]} pack(s))"
  else
    cp "$common/rule.json" "$dest/rule.json"
    echo "   WARNING: jq not found — installed the common pack only, without"
    echo "   language rules. Install jq and re-run to get the full standard."
  fi

  cp "$common/security-rule.json" "$dest/security-rule.json"

  if ! command -v ocr >/dev/null 2>&1; then
    echo "   NOTE: the 'ocr' CLI is not installed, so /review and /audit will fall"
    echo "   back to plain git-diff scope. To get deterministic scope:"
    echo "     npm install -g @alibaba-group/open-code-review"
    echo "   Delegation mode only — never run 'ocr config provider' on a private repo."
  fi
}

# ── Dispatch ─────────────────────────────────────────────────────────────────

if [ "$PET_ONLY" = true ]; then
  install_pet_only
  exit 0
fi

case "$TARGET" in
  claude) install_claude ;;
  codex)  install_codex ;;
  deepseek) install_deepseek ;;
  gemini) install_gemini ;;
  hermes) install_hermes ;;
esac

install_review_rule_pack
