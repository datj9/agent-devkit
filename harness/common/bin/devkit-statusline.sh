#!/usr/bin/env bash
# devkit-statusline — Claude Code statusline for agent-devkit.
# Reads JSON from stdin, emits one animated formatted line.
#
# Shows:
#   [project]⠋ branch | Model·effort | ctx ████░░░░ 42% | sess … | week …
#
# Animation:
#   - 8-frame braille spinner advances on every statusline refresh (~300ms).
#   - Progress bars for ctx / sess / week with threshold colors.
#   Disable animation: export DEVKIT_STATUSLINE_ANIMATE=0
#
# Performance: refreshInterval is 1s and Claude Code cancels a run that is still
# going when the next one starts, so a slow run never renders. Keep forks out of
# the hot path: one jq per JSON source, and helpers assign via `printf -v`
# instead of being called in $(...). Must stay bash 3.2 compatible (macOS).
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PY_HELPER="${SCRIPT_DIR}/devkit-usage.py"

# ── Read statusline JSON from stdin ────────────────────────────────
PAYLOAD="$(cat)"
read -r NOW_EPOCH NOW_STAMP <<<"$(date '+%s %F %T')"

# ── Instrumentation: always-on, cheap. Helps devkit-doctor diagnose. ──
# Stash latest stdin + append one-line invocation record (~last 50 kept).
DEBUG_INPUT="/tmp/devkit-statusline-last-input.json"
DEBUG_LOG="/tmp/devkit-statusline.log"
printf '%s' "$PAYLOAD" > "$DEBUG_INPUT" 2>/dev/null || true
printf '%s pid=%s ppid=%s pwd=%s arg0=%s projdir=%s\n' \
  "$NOW_STAMP" "$$" "$PPID" "$PWD" "$0" "${CLAUDE_PROJECT_DIR:-<unset>}" >> "$DEBUG_LOG" 2>/dev/null || true
# Trim on ~1 call in 10 rather than every call: tail + mv is two forks.
if [ $((RANDOM % 10)) -eq 0 ] && [ -f "$DEBUG_LOG" ]; then
  tail -n 50 "$DEBUG_LOG" > "${DEBUG_LOG}.tmp" 2>/dev/null && mv "${DEBUG_LOG}.tmp" "$DEBUG_LOG" 2>/dev/null || true
fi

# Fields are joined with US (0x1f): a non-whitespace IFS keeps empty fields in place.
US=$'\x1f'
JQ_FIELDS='map(if . == null or . == false then "" else tostring end) | join("\u001f")'

IFS="$US" read -r SESSION_ID MODEL_DISPLAY MODEL_ID CWD JSON_CWD PROJECT_DIR \
  NATIVE_CTX_PCT NATIVE_5H_PCT NATIVE_7D_PCT NATIVE_7D_RESET NATIVE_5H_RESET NATIVE_CTX_SIZE EFFORT_LEVEL \
  TRANSCRIPT_PATH PC_HIT PC_WARM PC_EXPIRES PC_RECACHE PC_MISS_AT PC_MISS_CAUSE \
  <<<"$(printf '%s' "$PAYLOAD" | jq -r "[
    .session_id, .model.display_name, .model.id,
    .workspace.current_dir, .cwd, .workspace.project_dir,
    .context_window.used_percentage,
    .rate_limits.five_hour.used_percentage, .rate_limits.seven_day.used_percentage,
    .rate_limits.seven_day.resets_at, .rate_limits.five_hour.resets_at,
    .context_window.context_window_size, .effort.level,
    .transcript_path, .prompt_cache.hit_ratio, .prompt_cache.warm, .prompt_cache.expires_at,
    .prompt_cache.recache_tokens_if_cold, .prompt_cache.last_miss_at, .prompt_cache.last_miss_cause
  ] | $JQ_FIELDS" 2>/dev/null)"

[ -z "$CWD" ] && CWD="$JSON_CWD"
[ -z "$CWD" ] && CWD="$PWD"
[ -z "$PROJECT_DIR" ] && PROJECT_DIR="$CWD"

PROJECT_NAME="${PROJECT_DIR%/}"
PROJECT_NAME="${PROJECT_NAME##*/}"

# ── Git branch (best-effort, fast) ─────────────────────────────────
BRANCH="$(git -C "$PROJECT_DIR" symbolic-ref --quiet --short HEAD 2>/dev/null \
  || git -C "$PROJECT_DIR" rev-parse --short HEAD 2>/dev/null || true)"

# ── Auth status (from cached auth-check hook result) ──────────────
AUTH_CACHE="/tmp/devkit-auth-status.json"
AUTH_EXPIRED=""
if [ -f "$AUTH_CACHE" ]; then
  AUTH_LOGGED_IN="$(jq -r '.loggedIn // false' "$AUTH_CACHE" 2>/dev/null || echo 'false')"
  if [ "$AUTH_LOGGED_IN" != "true" ]; then
    AUTH_EXPIRED="1"
  fi
fi

# ── Context window size ────────────────────────────────────────────
# Prefer stdin's context_window.context_window_size, else infer from model name.
if [ -n "$NATIVE_CTX_SIZE" ] && [ "$NATIVE_CTX_SIZE" -gt 0 ] 2>/dev/null; then
  CTX_MAX="$NATIVE_CTX_SIZE"
else
  CTX_MAX=200000
  case "$MODEL_DISPLAY $MODEL_ID" in
    *1M*|*1m*) CTX_MAX=1000000 ;;
  esac
fi
if [ -n "${CLAUDE_CONTEXT_MAX:-}" ] && [ "$CLAUDE_CONTEXT_MAX" -gt 0 ] 2>/dev/null; then
  CTX_MAX="$CLAUDE_CONTEXT_MAX"
fi

# ── Plan limits ────────────────────────────────────────────────────
PLAN_FILE=""
for candidate in \
  "$CWD/.claude/devkit-plan.json" \
  "$PROJECT_DIR/.claude/devkit-plan.json" \
  "${HOME:-}/.claude/devkit-plan.json"; do
  if [ -f "$candidate" ]; then
    PLAN_FILE="$candidate"
    break
  fi
done

SESSION_BUDGET=44000000
WEEKLY_BUDGET=880000000
PET_NAME=""
PET_MOTION=""
if [ -n "$PLAN_FILE" ]; then
  IFS="$US" read -r PLAN_SESSION PLAN_WEEKLY PET_NAME PET_MOTION \
    <<<"$(jq -r "[.session_tokens, .weekly_tokens, .statusline_pet, .statusline_pet_motion] | $JQ_FIELDS" "$PLAN_FILE" 2>/dev/null)"
  [ -n "$PLAN_SESSION" ] && SESSION_BUDGET="$PLAN_SESSION"
  [ -n "$PLAN_WEEKLY" ] && WEEKLY_BUDGET="$PLAN_WEEKLY"
fi

# ── Aggregate usage via Python helper (fallback + frame counter) ───
# We always run the helper because we need `frame` for the spinner, and
# the fallback window numbers in case stdin lacks native rate-limit data.
USAGE_JSON='{}'
if command -v python3 >/dev/null 2>&1 && [ -f "$PY_HELPER" ]; then
  # ccs account instances keep transcripts under $CLAUDE_CONFIG_DIR/projects.
  CCS_PROJECTS=""
  [ -n "${CLAUDE_CONFIG_DIR:-}" ] && [ -d "${CLAUDE_CONFIG_DIR%/}/projects" ] && CCS_PROJECTS="${CLAUDE_CONFIG_DIR%/}/projects"
  USAGE_JSON="$(DEVKIT_TRANSCRIPT_PATHS="${DEVKIT_TRANSCRIPT_PATHS:-}${CCS_PROJECTS:+:$CCS_PROJECTS}" \
    python3 "$PY_HELPER" "$SESSION_ID" 2>/dev/null || echo '{}')"
fi

IFS="$US" read -r CTX_TOK W5H_TOK W7D_TOK \
  <<<"$(printf '%s' "$USAGE_JSON" | jq -r "[.context_tokens, .window_5h_tokens, .window_7d_tokens] | map(. // 0) | $JQ_FIELDS" 2>/dev/null)"

# ── Per-invocation frame counter ───────────────────────────────────
# Advances one per statusline call so animation never repeats the same
# frame twice in a row, regardless of Claude Code's refresh cadence.
FRAME_FILE="/tmp/devkit-statusline-frame.count"
FRAME=0
if [ -f "$FRAME_FILE" ]; then
  read -r FRAME < "$FRAME_FILE" 2>/dev/null
  case "${FRAME:-}" in "" | *[!0-9]*) FRAME=0 ;; esac
  FRAME=$(( (FRAME + 1) % 48 ))  # 48 = lcm of the 8-step wave and 12-hue cycle
fi
printf '%s' "$FRAME" > "$FRAME_FILE" 2>/dev/null || true

# pct10 VAR USED MAX — sets VAR to percent * 10 as an integer, e.g. 11.4% -> 114.
pct10() {
  local used="$2" max="$3" scaled
  case "$used$max" in "" | *[!0-9]*) printf -v "$1" '0'; return ;; esac
  [ "$max" -eq 0 ] && { printf -v "$1" '0'; return; }
  scaled=$(( used * 1000 / max ))
  [ "$scaled" -gt 9999 ] && scaled=9999
  printf -v "$1" '%d' "$scaled"
}

# native_pct10 VAR VALUE — native percents arrive as "32" or "14.000000000000002";
# rounds to one decimal in bash, falling back to awk only for exotic formats.
native_pct10() {
  local value="$2" whole fraction
  case "$value" in
  "" | *[!0-9.]* | *.*.*)
    printf -v "$1" '%s' "$(awk -v v="$value" 'BEGIN { printf "%d", (v * 10) + 0.5 }')"
    return ;;
  esac
  whole="${value%%.*}"
  fraction="${value#"$whole"}"
  fraction="${fraction#.}00"
  printf -v "$1" '%d' $(( 10#${whole:-0} * 10 + 10#${fraction:0:1} + (10#${fraction:1:1} >= 5 ? 1 : 0) ))
}

# ctx: ALWAYS use transcript tail — native .context_window.used_percentage
# from CCS rounds to integers (10K-token jumps on 1M), while the transcript
# gives us decimal precision that visibly moves every turn.
pct10 CTX_PCT10 "$CTX_TOK" "$CTX_MAX"
# Transcript unavailable (helper failed / file not found) -> use the native value.
if [ "$CTX_PCT10" -eq 0 ] 2>/dev/null && [ -n "$NATIVE_CTX_PCT" ]; then
  native_pct10 CTX_PCT10 "$NATIVE_CTX_PCT"
fi

# ── Cross-tab rate-limit sync (Option A: latest-write-wins, 5-min TTL) ──
# Every tab's CCS has its own rate-limit cache with different staleness.
# We publish our observed native values to a shared file and prefer whichever
# values were written most recently across all tabs. This means an active tab
# in another terminal that just got fresh CCS data will lift all other active
# tabs' statuslines too. Idle tabs can't be helped — Claude Code won't re-
# invoke their statusline without user activity.
# Per-account: ccs account instances (`ccs long`) run with CLAUDE_CONFIG_DIR=~/.ccs/instances/<name>
# and have their own weekly quota, so they must not share one cache with the default account.
case "${CLAUDE_CONFIG_DIR:-}" in
"" | "${HOME:-}/.claude" | "${HOME:-}/.claude/") RL_ACCOUNT="" ;;
*) RL_ACCOUNT="${CLAUDE_CONFIG_DIR%/}"; RL_ACCOUNT="-${RL_ACCOUNT##*/}" ;;
esac
SHARED_RL_FILE="/tmp/devkit-rate-limits${RL_ACCOUNT}.json"
SHARED_RL_TTL=300

# Publish our values if we have them
if [ -n "$NATIVE_5H_PCT" ] || [ -n "$NATIVE_7D_PCT" ]; then
  # seven_day_resets_at feeds /delegate's quota-gate.sh (day-of-week budget).
  printf '{"ts":%s,"five_hour":%s,"seven_day":%s,"seven_day_resets_at":%s,"five_hour_resets_at":%s}' \
    "$NOW_EPOCH" \
    "${NATIVE_5H_PCT:-null}" \
    "${NATIVE_7D_PCT:-null}" \
    "${NATIVE_7D_RESET:-null}" \
    "${NATIVE_5H_RESET:-null}" \
    > "${SHARED_RL_FILE}.tmp" 2>/dev/null
  mv -f "${SHARED_RL_FILE}.tmp" "$SHARED_RL_FILE" 2>/dev/null || true
fi

# Read back — use whichever is in shared (may be us, may be another tab's
# more-recent write). Fall through if shared is stale.
if [ -f "$SHARED_RL_FILE" ]; then
  IFS="$US" read -r SHARED_TS SHARED_5H SHARED_7D SHARED_5H_RESET SHARED_7D_RESET \
    <<<"$(jq -r "[.ts, .five_hour, .seven_day, .five_hour_resets_at, .seven_day_resets_at] | $JQ_FIELDS" "$SHARED_RL_FILE" 2>/dev/null)"
  case "${SHARED_TS:-}" in "" | *[!0-9]*) SHARED_TS=0 ;; esac
  SHARED_AGE=$(( NOW_EPOCH - SHARED_TS ))
  if [ "$SHARED_AGE" -lt "$SHARED_RL_TTL" ] 2>/dev/null; then
    [ -n "$SHARED_5H" ] && NATIVE_5H_PCT="$SHARED_5H"
    [ -n "$SHARED_7D" ] && NATIVE_7D_PCT="$SHARED_7D"
    [ -z "$NATIVE_5H_RESET" ] && [ -n "$SHARED_5H_RESET" ] && NATIVE_5H_RESET="$SHARED_5H_RESET"
  fi

  # Last-known native values outlive the 5-min TTL while their window is still open:
  # a payload without rate_limits (it happens intermittently) must not drop us to the
  # transcript estimate. A window whose resets_at has passed has reset -> 0%.
  for w in five_hour seven_day; do
    if [ "$w" = five_hour ]; then
      [ -n "$NATIVE_5H_PCT" ] && continue
      lk_pct="$SHARED_5H"; lk_reset="$SHARED_5H_RESET"
    else
      [ -n "$NATIVE_7D_PCT" ] && continue
      lk_pct="$SHARED_7D"; lk_reset="$SHARED_7D_RESET"
    fi
    case "$lk_reset" in "" | *[!0-9]*) continue ;; esac
    [ -n "$lk_pct" ] || continue
    [ "$lk_reset" -le "$NOW_EPOCH" ] && lk_pct=0
    if [ "$w" = five_hour ]; then
      NATIVE_5H_PCT="$lk_pct"
      [ -z "$NATIVE_5H_RESET" ] && [ "$lk_reset" -gt "$NOW_EPOCH" ] && NATIVE_5H_RESET="$lk_reset"
    else
      NATIVE_7D_PCT="$lk_pct"
    fi
  done
fi

# sess / week: prefer native rate-limit fields (they match Anthropic's /usage).
# Native values are cached by CCS and refresh slowly — that's a CCS concern,
# not fixable here. Fall back to transcript aggregation vs plan budget only
# when the CLI doesn't expose rate-limit fields at all.
if [ -n "$NATIVE_5H_PCT" ]; then
  native_pct10 SESS_PCT10 "$NATIVE_5H_PCT"
  SESS_SRC="native"
else
  pct10 SESS_PCT10 "$W5H_TOK" "$SESSION_BUDGET"
  SESS_SRC="estimate"
  # The transcript estimate counts cache reads, so it can read 400%+. It is only
  # rendered when it stays plausible; otherwise the segment shows "—" (unknown).
  [ "$SESS_PCT10" -gt 1000 ] 2>/dev/null && SESS_SRC="unknown"
fi

if [ -n "$NATIVE_7D_PCT" ]; then
  native_pct10 WEEK_PCT10 "$NATIVE_7D_PCT"
  WEEK_SRC="native"
else
  pct10 WEEK_PCT10 "$W7D_TOK" "$WEEKLY_BUDGET"
  WEEK_SRC="estimate"
  [ "$WEEK_PCT10" -gt 1000 ] 2>/dev/null && WEEK_SRC="unknown"
fi

# ── ANSI + glyphs ──────────────────────────────────────────────────
RESET=$'\033[0m'
ITALIC=$'\033[3m'

# ── Palette: Catppuccin Mocha, 24-bit truecolor ───────────────────
# Colors are "R;G;B" strings. fg256* keep their names but now take RGB.
P_OVERLAY="108;112;134"
P_SURFACE="69;71;90"; P_TRACK="49;50;68"
P_GREEN="166;227;161"; P_YELLOW="249;226;175"; P_PEACH="250;179;135"; P_RED="243;139;168"
P_MAUVE="203;166;247"; P_LAVENDER="180;190;254"; P_SAPPHIRE="116;199;236"
P_TEAL="148;226;213"
EMPTY_COLOR="$P_TRACK"   # unfilled bar track

# color_for_pct VAR PCT — smooth usage gradient: green 0% -> yellow 50% -> peach 75% -> red 100%.
color_for_pct() {
  local pct="$2"
  [ "$pct" -lt 0 ] 2>/dev/null && pct=0
  [ "$pct" -gt 100 ] 2>/dev/null && pct=100
  local from to step span
  if   [ "$pct" -le 50 ]; then from="$P_GREEN";  to="$P_YELLOW"; step=$pct;          span=50
  elif [ "$pct" -le 75 ]; then from="$P_YELLOW"; to="$P_PEACH";  step=$((pct - 50)); span=25
  else                         from="$P_PEACH";  to="$P_RED";    step=$((pct - 75)); span=25
  fi
  local r1 g1 b1 r2 g2 b2
  IFS=';' read -r r1 g1 b1 <<<"$from"; IFS=';' read -r r2 g2 b2 <<<"$to"
  printf -v "$1" '%d;%d;%d' $((r1 + (r2 - r1) * step / span)) $((g1 + (g2 - g1) * step / span)) $((b1 + (b2 - b1) * step / span))
}

# fg256* VAR RGB — set VAR to the SGR code for a truecolor foreground.
fg256()     { printf -v "$1" '\033[38;2;%sm' "$2"; }
fg256bold() { printf -v "$1" '\033[1;38;2;%sm' "$2"; }
fg256dim()  { printf -v "$1" '\033[38;2;%sm' "$2"; }  # palette already muted; SGR 2 washes truecolor out

ANIMATE="${DEVKIT_STATUSLINE_ANIMATE:-1}"
SPINNER_FRAMES=('⣾' '⣽' '⣻' '⢿' '⡿' '⣟' '⣯' '⣷')

# bar VAR P10 — fancy progress bar, 8 chars wide, each with 8 sub-block fill levels
# (64 visible resolution steps). Colors:
#   - filled: 11-step gradient green→red based on overall percent
#   - scan shimmer: one filled block each frame rendered bold to create a
#     subtle sweeping highlight across the filled area (animation off → absent)
#   - trailing sub-block: same hue as the rest, 1/8-step precision
#   - empty tail: dim gray for low contrast so the filled part pops
#   - caps: ▕ and ▏ in soft gray, hinting at a rounded track
bar() {
  local p10="$2" width=8
  [ "$p10" -lt 0 ] 2>/dev/null && p10=0
  [ "$p10" -gt 1000 ] 2>/dev/null && p10=1000
  local subunits=$(( p10 * width * 8 / 1000 ))
  local full=$(( subunits / 8 ))
  local frac=$(( subunits % 8 ))
  local empty=$(( width - full - (frac>0?1:0) ))
  [ "$empty" -lt 0 ] && empty=0

  local base_color; color_for_pct base_color $(( p10 / 10 ))

  local scan_pos=-1
  if [ "$ANIMATE" = "1" ] && [ "$full" -gt 1 ]; then
    scan_pos=$(( FRAME % full ))
  fi

  local FG FG_BRIGHT FG_EMPTY
  fg256 FG "$base_color"
  fg256bold FG_BRIGHT "$base_color"
  fg256dim FG_EMPTY "$EMPTY_COLOR"

  local out=""
  local i
  for (( i=0; i<full; i++ )); do
    if [ "$i" -eq "$scan_pos" ]; then
      out+="${FG_BRIGHT}━${RESET}"
    else
      out+="${FG}━${RESET}"
    fi
  done
  if [ "$frac" -gt 0 ]; then
    # thin-line bar: a partial cell renders as a half-line in the fill color
    if [ "$frac" -ge 4 ]; then out+="${FG}━${RESET}"; else out+="${FG}╸${RESET}"; fi
  fi
  for (( i=0; i<empty; i++ )); do
    out+="${FG_EMPTY}━${RESET}"
  done
  printf -v "$1" '%s' "$out"
}

# fmt_pct_colored VAR P10 — decimal percent, colored to match the bar hue.
fmt_pct_colored() {
  local p10="$2" pct_color pct_sgr
  color_for_pct pct_color $(( p10 / 10 ))
  fg256bold pct_sgr "$pct_color"
  printf -v "$1" '%s%d.%d%%%s' "$pct_sgr" $((p10/10)) $((p10%10)) "$RESET"
}

# ── Animated loader: braille spinner + 3-cell equalizer wave ──────
# Every refresh advances FRAME by one (statusLine.refreshInterval: 1 keeps it
# moving while idle). The spinner turns, the wave cells rise and fall out of
# phase, and every cell walks the Catppuccin rainbow one hue per frame, so the
# loader shifts both shape and color on each tick.
WAVE=('▁' '▂' '▃' '▅' '▇' '▅' '▃' '▂')
RAINBOW=("245;194;231" "203;166;247" "180;190;254" "137;180;250" "116;199;236" "137;220;235"
         "148;226;213" "166;227;161" "249;226;175" "250;179;135" "235;160;172" "243;139;168")
SPINNER=""
if [ "$ANIMATE" = "1" ]; then
  fg256bold sgr "${RAINBOW[$((FRAME % 12))]}"
  SPINNER="${sgr}${SPINNER_FRAMES[$((FRAME % 8))]}${RESET}"
  for c in 0 1 2; do
    fg256 sgr "${RAINBOW[$(((FRAME + c * 2) % 12))]}"
    SPINNER+="${sgr}${WAVE[$(((FRAME + c * 3) % 8))]}${RESET}"
  done
fi

fg256 C_OVERLAY "$P_OVERLAY"
fg256 C_SURFACE "$P_SURFACE"
fg256 C_TEAL "$P_TEAL"
fg256 C_PEACH "$P_PEACH"
fg256 C_LAVENDER "$P_LAVENDER"
fg256bold C_MAUVE_BOLD "$P_MAUVE"
fg256bold C_SAPPHIRE_BOLD "$P_SAPPHIRE"
fg256bold C_RED_BOLD "$P_RED"

# Soft dotted divider — sits more quietly between sections than │
SEP="${C_SURFACE}│${RESET}"

# ── Model label ────────────────────────────────────────────────────
MODEL_LABEL="${MODEL_DISPLAY:-${MODEL_ID:-claude}}"
if [ -n "$EFFORT_LEVEL" ]; then
  MODEL_LABEL="${MODEL_LABEL}${C_OVERLAY}·${RESET}${C_TEAL}effort:${EFFORT_LEVEL}${RESET}"
fi

# ── Compose ────────────────────────────────────────────────────────
BRANCH_PART=""
[ -n "$BRANCH" ] && BRANCH_PART=" ${C_PEACH}⎇ ${ITALIC}${BRANCH}${RESET}"
MODEL_LABEL="${C_MAUVE_BOLD}${MODEL_LABEL}${RESET}"

SPINNER_PART=""
[ -n "$SPINNER" ] && SPINNER_PART="${SPINNER} "

# Project name: dim brackets, bold cyan name
PROJECT_PART="${C_SAPPHIRE_BOLD}${PROJECT_NAME}${RESET}"

# Auth expired indicator — red blinking warning when session is not logged in
AUTH_PART=""
if [ -n "$AUTH_EXPIRED" ]; then
  AUTH_PART=" ${C_RED_BOLD}● SESSION EXPIRED${RESET}"
fi

LABEL="$C_OVERLAY"  # muted labels for ctx/sess/week

# meter VAR P10 SRC — bar + percent, or a muted "—" when the value is unknown.
meter() {
  if [ "$3" = "unknown" ]; then printf -v "$1" '%s—%s' "$C_OVERLAY" "$RESET"; return; fi
  local meter_bar meter_pct
  bar meter_bar "$2"
  fmt_pct_colored meter_pct "$2"
  printf -v "$1" '%s %s' "$meter_bar" "$meter_pct"
}

# 5-hour quota reset: local clock time + countdown, e.g. "↻ 14:30 (2h05m)".
# resets_at may be epoch seconds or ISO-8601.
SESS_RESET_PART=""
NATIVE_5H_RESET_EPOCH=""
if [ -n "${NATIVE_5H_RESET:-}" ] && [ "$NATIVE_5H_RESET" != "null" ]; then
  r5="$NATIVE_5H_RESET"
  case "$r5" in
  *[!0-9]*) r5="$(python3 -c 'import sys,datetime;print(int(datetime.datetime.fromisoformat(sys.argv[1].replace("Z","+00:00")).timestamp()))' "$r5" 2>/dev/null)" ;;
  esac
  if [ -n "$r5" ]; then
    NATIVE_5H_RESET_EPOCH="$r5"
    left=$(( r5 - NOW_EPOCH ))
    if [ "$left" -gt 0 ]; then
      printf -v SESS_RESET_PART ' %s↻ %s%s%s (%dh%02dm)%s' \
        "$C_LAVENDER" "$(date -r "$r5" +%H:%M)" "$RESET" "$C_OVERLAY" $((left / 3600)) $(((left % 3600) / 60)) "$RESET"
    fi
  fi
fi

bar CTX_BAR "$CTX_PCT10"
fmt_pct_colored CTX_PCT_TEXT "$CTX_PCT10"
meter SESS_METER "$SESS_PCT10" "$SESS_SRC"
meter WEEK_METER "$WEEK_PCT10" "$WEEK_SRC"

# Pixel pet (opt-in: statusline_pet in devkit-plan.json). Any failure falls through to the
# plain line below, so a pet can never break the statusline.
if [ -n "$PET_NAME" ] && [ "$PET_NAME" != "none" ] && [ -f "$SCRIPT_DIR/devkit-statusline-pet.sh" ]; then
  # shellcheck source=devkit-statusline-pet.sh
  . "$SCRIPT_DIR/devkit-statusline-pet.sh"
  render_pet_statusline && exit 0
fi

printf '%s%s%s%s %s %s %s %sctx%s %s %s %s %ssess%s %s%s %s %sweek%s %s' \
  "$SPINNER_PART" \
  "$PROJECT_PART" \
  "$BRANCH_PART" \
  "$AUTH_PART" \
  "$SEP" "$MODEL_LABEL" \
  "$SEP" "$LABEL" "$RESET" "$CTX_BAR" "$CTX_PCT_TEXT" \
  "$SEP" "$LABEL" "$RESET" "$SESS_METER" "$SESS_RESET_PART" \
  "$SEP" "$LABEL" "$RESET" "$WEEK_METER"
