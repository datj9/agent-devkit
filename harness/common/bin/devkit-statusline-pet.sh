# devkit-statusline-pet.sh — the pixel-pet layout of devkit-statusline.sh, sourced by it.
# Uses the caller's state (percentages, resets, prompt-cache fields, segment strings) and
# prints four rows: the pet on the left, the header and three meters beside it. One mood
# and at most one note are shown, most urgent first. Bash 3.2 compatible (macOS).

PET_STATE_DIR="${DEVKIT_PET_STATE_DIR:-${CLAUDE_CONFIG_DIR:-${HOME:-}/.claude}/devkit-pet}"
PET_PY="$SCRIPT_DIR/devkit-pet.py"
PET_HOLD_SECONDS=30     # a calmer mood must last this long before the pet relaxes (no flicker)
PET_IDLE_SECONDS=60     # no transcript write for this long and the pet falls asleep
PET_ACTIVE_SECONDS=15   # a transcript write this recent means Claude is working
PET_EVENT_SECONDS=3     # a new prompt, a finished turn or a failed tool shows this long
PET_TOOL_SECONDS=600    # past this a tool event is stale: the session died mid-tool
PET_TYPING_SECONDS=2    # a keystroke this recent (the pet-typing mod) means you are typing
PET_AGENT_MINUTES=30    # a subagent with no SubagentStop for this long is not counted
FORECAST_WINDOW=1800    # the 5-hour burn rate is measured over the last 30 minutes...
FORECAST_MIN_SPAN=600   # ...from at least 10 minutes of samples
WEEK_SECONDS=604800

fg256 C_YELLOW "$P_YELLOW"
fg256 C_GREEN "$P_GREEN"
fg256bold C_PEACH_BOLD "$P_PEACH"

# to_epoch VAR VALUE — resets arrive as epoch seconds or ISO-8601.
to_epoch() {
  case "$2" in
  "" | null) printf -v "$1" '%s' "" ;;
  *[!0-9]*) printf -v "$1" '%s' "$(python3 -c 'import sys,datetime;print(int(datetime.datetime.fromisoformat(sys.argv[1].replace("Z","+00:00")).timestamp()))' "$2" 2>/dev/null)" ;;
  *) printf -v "$1" '%s' "$2" ;;
  esac
}

# prepare_state_dir — a private directory under the user's config; never follow a symlink there.
prepare_state_dir() {
  case "$PET_STATE_DIR" in "" | /devkit-pet | /.claude/devkit-pet) return 1 ;; esac
  [ -L "$PET_STATE_DIR" ] && return 1
  mkdir -p -m 700 "$PET_STATE_DIR" 2>/dev/null
  [ -d "$PET_STATE_DIR" ]
}

# ── 5-hour burn rate ───────────────────────────────────────────────
# One "epoch pct10" sample a minute (or on change), per account like the window itself.
RATE_HISTORY="$PET_STATE_DIR/devkit-rate-history${RL_ACCOUNT}.txt"

record_rate_sample() {
  [ "$SESS_SRC" = "native" ] || return 0
  local epoch pct last_epoch=0 last_pct=-1 count=0
  if [ -f "$RATE_HISTORY" ]; then
    while read -r epoch pct; do
      case "$epoch$pct" in "" | *[!0-9]*) continue ;; esac
      last_epoch=$epoch; last_pct=$pct; count=$((count + 1))
    done < "$RATE_HISTORY"
  fi
  [ "$SESS_PCT10" -ne "$last_pct" ] || [ $((NOW_EPOCH - last_epoch)) -ge 60 ] || return 0
  {
    if [ "$count" -ge 120 ]; then tail -n 59 "$RATE_HISTORY"; elif [ -f "$RATE_HISTORY" ]; then cat "$RATE_HISTORY"; fi
    printf '%s %s\n' "$NOW_EPOCH" "$SESS_PCT10"
  } > "$RATE_HISTORY.$$" 2>/dev/null && mv -f "$RATE_HISTORY.$$" "$RATE_HISTORY" 2>/dev/null || rm -f "$RATE_HISTORY.$$" 2>/dev/null
  return 0
}

# forecast_runout VAR — when the 5-hour window runs out at the recent pace, if that comes
# before its reset; empty when there is no trend yet, usage is flat, or the reset wins.
forecast_runout() {
  local epoch pct base_epoch="" base_pct="" span rise runout_epoch
  printf -v "$1" '%s' ""
  [ -f "$RATE_HISTORY" ] && [ -n "$SESS_RESET_EPOCH" ] || return 0
  while read -r epoch pct; do
    case "$epoch$pct" in "" | *[!0-9]*) continue ;; esac
    # A reading above today's means the window reset after it: start over from later samples.
    if [ "$pct" -gt "$SESS_PCT10" ]; then base_epoch=""; continue; fi
    if [ -z "$base_epoch" ] && [ "$epoch" -ge $((NOW_EPOCH - FORECAST_WINDOW)) ]; then
      base_epoch=$epoch; base_pct=$pct
    fi
  done < "$RATE_HISTORY"
  [ -n "$base_epoch" ] || return 0
  span=$((NOW_EPOCH - base_epoch)); rise=$((SESS_PCT10 - base_pct))
  [ "$span" -ge "$FORECAST_MIN_SPAN" ] && [ "$rise" -gt 0 ] || return 0
  runout_epoch=$((NOW_EPOCH + (1000 - SESS_PCT10) * span / rise))
  [ "$runout_epoch" -lt "$SESS_RESET_EPOCH" ] && printf -v "$1" '%s' "$runout_epoch"
  return 0
}

# ── Weekly pace: used % against the share of the week already gone ──
WEEK_PACE_PART=""
WEEK_NOTE=""
week_pace() {
  local left elapsed elapsed10 ahead10 runout_in tenths
  [ "$WEEK_SRC" = "native" ] && [ -n "$WEEK_RESET_EPOCH" ] || return 0
  left=$((WEEK_RESET_EPOCH - NOW_EPOCH)); elapsed=$((WEEK_SECONDS - left))
  [ "$left" -gt 0 ] && [ "$elapsed" -gt 3600 ] || return 0
  elapsed10=$((elapsed * 1000 / WEEK_SECONDS)); ahead10=$((WEEK_PCT10 - elapsed10))
  if [ "$ahead10" -ge 100 ]; then
    WEEK_PACE_PART="${C_PEACH}+$((ahead10 / 10))% ahead of pace${RESET}"
  else
    WEEK_PACE_PART="${C_OVERLAY}on pace${RESET}"
  fi
  [ "$ahead10" -ge 150 ] && [ "$WEEK_PCT10" -ge 500 ] || return 0
  runout_in=$(((1000 - WEEK_PCT10) * elapsed / WEEK_PCT10))
  [ "$runout_in" -lt "$left" ] || return 0
  tenths=$((runout_in * 10 / 86400))
  WEEK_NOTE="~$((tenths / 10)).$((tenths % 10)) days left at this pace"
}

# ── Prompt cache (stdin .prompt_cache) ────────────────────────────
CACHE_PART=""
CACHE_NOTE=""
CACHE_EXPIRING=""
prompt_cache() {
  local hit="" digits left minutes miss_epoch
  case "$PC_HIT" in
  "") return 0 ;;
  1 | 1.*) hit=100 ;;
  0.*) digits="${PC_HIT#0.}000"; hit=$((10#${digits:0:2} + (10#${digits:2:1} >= 5 ? 1 : 0))) ;;
  *) return 0 ;;
  esac
  local hit_color="$C_GREEN"
  [ "$hit" -lt 90 ] && hit_color="$C_YELLOW"
  [ "$hit" -lt 70 ] && hit_color="$C_RED_BOLD"
  CACHE_PART="${C_OVERLAY}◎ cache${RESET} ${hit_color}${hit}%${RESET}"
  left=-1
  case "$PC_EXPIRES" in "" | *[!0-9]*) ;; *) left=$((PC_EXPIRES - NOW_EPOCH)) ;; esac
  # An active session keeps refreshing the cache, so the countdown only shows once it is low.
  if [ "$PC_WARM" = "true" ] && [ "$left" -gt 0 ]; then
    if [ "$left" -le 300 ]; then
      minutes=$(((left + 59) / 60))
      # ⏱ is drawn two columns wide by many terminals but counted as one: the space keeps it off the digits.
      CACHE_PART+=" ${C_PEACH_BOLD}⏱ ${minutes}m${RESET}"
      CACHE_EXPIRING=1
      CACHE_NOTE="cache cools in ${minutes}m · next turn rewrites $(( ${PC_RECACHE:-0} / 1000 ))k tokens"
    fi
  else
    CACHE_PART+=" ${C_SAPPHIRE_BOLD}❄ cold${RESET}"
  fi
  to_epoch miss_epoch "$PC_MISS_AT"
  if [ -n "$miss_epoch" ] && [ $((NOW_EPOCH - miss_epoch)) -le 120 ]; then
    CACHE_EXPIRING=""
    CACHE_NOTE="cache miss: ${PC_MISS_CAUSE:-unknown cause}"
  fi
}

transcript_idle_seconds() {
  local mtime=""
  printf -v "$1" '%s' -1
  [ -n "$TRANSCRIPT_PATH" ] && [ -f "$TRANSCRIPT_PATH" ] || return 0
  mtime="$(stat -c %Y "$TRANSCRIPT_PATH" 2>/dev/null || stat -f %m "$TRANSCRIPT_PATH" 2>/dev/null)"
  case "$mtime" in "" | *[!0-9]*) return 0 ;; esac
  printf -v "$1" '%s' $((NOW_EPOCH - mtime))
}

file_age_seconds() {  # file_age_seconds VAR PATH — empty when the file is missing
  local mtime=""
  printf -v "$1" '%s' ""
  [ -f "$2" ] || return 0
  mtime="$(stat -c %Y "$2" 2>/dev/null || stat -f %m "$2" 2>/dev/null)"
  case "$mtime" in "" | *[!0-9]*) return 0 ;; esac
  printf -v "$1" '%s' $((NOW_EPOCH - mtime))
}

# ── What Claude and you are doing: hooks/pet-event.sh and the pet-typing mod ──
EVENT_ACTIVITY="" EVENT_FACE="" EVENT_NOTE=""
read_pet_event() {  # read_pet_event TRANSCRIPT_IDLE
  local event="" tool="" epoch=0 age typed_age agents=0
  [ -f "$PET_STATE_DIR/devkit-pet-event-${SESSION_ID:-default}.txt" ] \
    && read -r event tool epoch < "$PET_STATE_DIR/devkit-pet-event-${SESSION_ID:-default}.txt" 2>/dev/null
  case "$epoch" in "" | *[!0-9]*) epoch=0 ;; esac
  age=$((NOW_EPOCH - epoch))
  case "$event" in
  # A permission prompt lasts until the transcript moves on past it.
  waiting)
    if { [ "$1" -lt 0 ] && [ "$age" -le "$PET_TOOL_SECONDS" ]; } || { [ "$1" -ge 0 ] && [ "$1" -ge "$age" ]; }; then
      EVENT_ACTIVITY=waving EVENT_FACE="✋" EVENT_NOTE="waiting for you"
    fi
    ;;
  error) [ "$age" -le "$PET_EVENT_SECONDS" ] && EVENT_ACTIVITY=alert EVENT_FACE="✗" EVENT_NOTE="$tool failed" ;;
  prompt) [ "$age" -le "$PET_EVENT_SECONDS" ] && EVENT_ACTIVITY=waving EVENT_FACE="!" ;;
  done) [ "$age" -le "$PET_EVENT_SECONDS" ] && EVENT_ACTIVITY=waving EVENT_FACE="🎉" ;;
  tool)
    if [ "$age" -le "$PET_TOOL_SECONDS" ]; then
      case "$tool" in
      Read | Grep | Glob | LS | WebFetch | WebSearch | NotebookRead) EVENT_ACTIVITY=reading EVENT_FACE="📖 $tool" ;;
      *) EVENT_ACTIVITY=working EVENT_FACE="⌨ $tool" ;;
      esac
    fi
    ;;
  esac
  if [ "$EVENT_ACTIVITY" != "waving" ] && [ "$EVENT_ACTIVITY" != "alert" ]; then
    file_age_seconds typed_age "$PET_STATE_DIR/devkit-pet-typing-${SESSION_ID:-default}.txt"
    [ -n "$typed_age" ] && [ "$typed_age" -le "$PET_TYPING_SECONDS" ] && EVENT_ACTIVITY=working EVENT_FACE="✎" EVENT_NOTE=""
  fi
  if [ -d "$PET_STATE_DIR/devkit-pet-agents-${SESSION_ID:-default}" ]; then
    agents=$(find "$PET_STATE_DIR/devkit-pet-agents-${SESSION_ID:-default}" -type f -mmin -"$PET_AGENT_MINUTES" 2>/dev/null | wc -l | tr -d ' ')
    [ "$agents" -gt 0 ] && EVENT_FACE="${EVENT_FACE:+$EVENT_FACE }⚙ $agents"
  fi
  return 0
}

# ── Mood: the most urgent signal wins and brings its note ─────────
MOOD="" FACE="" NOTE_ROW="" NOTE="" ACTIVITY=""
signal() {  # signal MOOD FACE ROW NOTE — first call wins
  [ -n "$MOOD" ] && return 0
  MOOD="$1"; FACE="$2"; NOTE_ROW="$3"; NOTE="$4"
}

mood_severity() {
  case "$2" in stressed) printf -v "$1" 2 ;; tired) printf -v "$1" 1 ;; *) printf -v "$1" 0 ;; esac
}

# hold_mood — escalate at once, but only relax after the calmer mood has lasted PET_HOLD_SECONDS.
hold_mood() {
  local state="$PET_STATE_DIR/devkit-pet-mood-${SESSION_ID:-default}.txt"
  local shown="" pending="" since=0 candidate_level shown_level
  [ -f "$state" ] && read -r shown pending since < "$state" 2>/dev/null
  case "$since" in "" | *[!0-9]*) since=0 ;; esac
  [ -z "$shown" ] && shown="$MOOD"
  mood_severity candidate_level "$MOOD"; mood_severity shown_level "$shown"
  if [ "$candidate_level" -ge "$shown_level" ]; then
    shown="$MOOD"; pending="-"
  elif [ "$pending" = "$MOOD" ] && [ $((NOW_EPOCH - since)) -ge "$PET_HOLD_SECONDS" ]; then
    shown="$MOOD"; pending="-"
  elif [ "$pending" != "$MOOD" ]; then
    pending="$MOOD"; since="$NOW_EPOCH"
  fi
  printf '%s %s %s\n' "$shown" "$pending" "$since" > "$state.$$" 2>/dev/null \
    && mv -f "$state.$$" "$state" 2>/dev/null || rm -f "$state.$$" 2>/dev/null
  if [ "$shown" != "$MOOD" ]; then
    MOOD="$shown"
    case "$MOOD" in stressed) FACE="💦" ;; tired) FACE="😪" ;; esac
  fi
}

choose_mood() {
  local runout idle ctx_left
  forecast_runout runout
  [ -n "$runout" ] && signal stressed "💦" sess "runs out ~$(date -r "$runout" +%H:%M 2>/dev/null || date -d "@$runout" +%H:%M) at this pace, before the reset"
  if [ "$SESS_SRC" != "unknown" ] && [ "$SESS_PCT10" -ge 900 ]; then
    # Nearly full but resetting within 30 minutes is fine — no false alarm.
    if [ -z "$SESS_RESET_EPOCH" ] || [ $((SESS_RESET_EPOCH - NOW_EPOCH)) -gt 1800 ]; then
      signal stressed "💦" sess "near the 5-hour limit"
    fi
  fi
  [ "$WEEK_SRC" != "unknown" ] && [ "$WEEK_PCT10" -ge 900 ] && signal stressed "💦" week "near the weekly limit"
  [ -n "$WEEK_NOTE" ] && signal tired "😪" week "$WEEK_NOTE"
  if [ -n "$CACHE_NOTE" ]; then
    if [ -n "$CACHE_EXPIRING" ]; then signal tired "⏳" ctx "$CACHE_NOTE"; else signal tired "😪" ctx "$CACHE_NOTE"; fi
  fi
  if [ "$CTX_PCT10" -ge 700 ]; then
    ctx_left=$((CTX_MAX * (1000 - CTX_PCT10) / 1000 / 1000))
    signal tired "😪" ctx "/compact at the next natural stop · ${ctx_left}k tokens left"
  fi
  transcript_idle_seconds idle
  read_pet_event "$idle"
  # A long tool run, a permission prompt or your typing is not idleness.
  [ -z "$EVENT_ACTIVITY" ] && [ "$idle" -ge "$PET_IDLE_SECONDS" ] && signal sleepy "💤" "" ""
  signal happy "♪" "" ""
  hold_mood
  [ "$MOOD" = "happy" ] || return 0
  if [ -n "$EVENT_ACTIVITY" ]; then
    ACTIVITY="$EVENT_ACTIVITY"
    [ -n "$EVENT_NOTE" ] && NOTE_ROW=ctx NOTE="$EVENT_NOTE"
  elif [ "$idle" -ge 0 ] && [ "$idle" -lt "$PET_ACTIVE_SECONDS" ]; then
    ACTIVITY="working"
  fi
  [ -n "$EVENT_FACE" ] && FACE="$EVENT_FACE"
  return 0
}

# ── Pet rows: rendered once per pet/mood/frame, then read from a cache ──
PET_LINES=()
load_pet_rows() {
  local frame="$1" pet_json="$SCRIPT_DIR/../statusline/pets/${PET_NAME}.json" cache_dir="$SCRIPT_DIR/../.devkit/pet-cache"
  local cache line
  case "$PET_NAME" in *[!a-z0-9_-]*) return 1 ;; esac
  [ -f "$pet_json" ] || return 1
  cache="$cache_dir/${PET_NAME}-${MOOD}${ACTIVITY:+-$ACTIVITY}-${frame}.txt"
  if [ ! -s "$cache" ] || [ "$PET_PY" -nt "$cache" ] || [ "$pet_json" -nt "$cache" ]; then
    mkdir -p "$cache_dir" 2>/dev/null
    python3 "$PET_PY" rows --pet "$PET_NAME" --mood "$MOOD" --frame "$frame" ${ACTIVITY:+--activity "$ACTIVITY"} > "$cache.$$" 2>/dev/null \
      && mv -f "$cache.$$" "$cache" 2>/dev/null || { rm -f "$cache.$$"; return 1; }
  fi
  while IFS= read -r line; do PET_LINES+=("$line"); done < "$cache"
  [ "${#PET_LINES[@]}" -eq 5 ]
}

# pet_meter VAR LABEL P10 SRC EXTRA NOTE — one fixed-width meter row; percents right-aligned.
pet_meter() {
  local body pct_color pct_sgr pct_text bar_text
  if [ "$4" = "unknown" ]; then
    body="${C_OVERLAY}—${RESET}"
  else
    bar bar_text "$3"
    color_for_pct pct_color $(($3 / 10))
    fg256bold pct_sgr "$pct_color"
    printf -v pct_text '%d.%d%%' $(($3 / 10)) $(($3 % 10))
    printf -v body '%s %s%6s%s' "$bar_text" "$pct_sgr" "$pct_text" "$RESET"
  fi
  printf -v "$1" '%s%-4s%s %s%s%s' "$LABEL" "$2" "$RESET" "$body" "${5:+ $5}" "${6:+  ${C_YELLOW}← ${6}${RESET}}"
}

render_pet_statusline() {
  local frame=0 ctx_note="" sess_note="" week_note="" head ctx_row sess_row week_row
  SESS_RESET_EPOCH="${NATIVE_5H_RESET_EPOCH:-}"
  to_epoch WEEK_RESET_EPOCH "$NATIVE_7D_RESET"
  prepare_state_dir || return 1
  record_rate_sample
  week_pace
  prompt_cache
  choose_mood
  [ "${PET_MOTION:-subtle}" = "lively" ] && [ "$ANIMATE" = "1" ] && frame=$((FRAME % 4))
  # Activities are the one motion subtle keeps: each lasts only while something is happening.
  [ -n "$ACTIVITY" ] && [ "$ANIMATE" = "1" ] && frame=$((FRAME % 2))
  load_pet_rows "$frame" || return 1

  case "$NOTE_ROW" in ctx) ctx_note="$NOTE" ;; sess) sess_note="$NOTE" ;; week) week_note="$NOTE" ;; esac
  head="${C_OVERLAY}${PET_LINES[0]} ${FACE}${RESET}  ${PROJECT_PART}${BRANCH_PART}${AUTH_PART} ${SEP} ${MODEL_LABEL}"
  pet_meter ctx_row ctx "$CTX_PCT10" native "$CACHE_PART" "$ctx_note"
  pet_meter sess_row sess "$SESS_PCT10" "$SESS_SRC" "${SESS_RESET_PART# }" "$sess_note"
  pet_meter week_row week "$WEEK_PCT10" "$WEEK_SRC" "$WEEK_PACE_PART" "$week_note"
  printf '%s  %s\n%s  %s\n%s  %s\n%s  %s' \
    "${PET_LINES[1]}" "$head" "${PET_LINES[2]}" "$ctx_row" "${PET_LINES[3]}" "$sess_row" "${PET_LINES[4]}" "$week_row"
}
