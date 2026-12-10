# Shared helpers for the Trinity setup scripts: how they look, how they ask, how they log, and how they stop.
# A script loads it with
#
#   source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"
#
# and then calls start_script once, before anything else is printed.
#
# With "set -o pipefail", never pipe into "grep -q": it stops reading at the first match, the command
# before it then dies of SIGPIPE, and the whole test fails although it matched. Use grep … >/dev/null.
#
# Works with the bash 3.2 that comes with macOS (no associative arrays, no ${variable,,}, no read -t 0.5)
# and with the newer bash inside trinity-core.

# ── Settings a script may change before start_script ────────────────────────

total_steps=0                 # "Step 3 of total_steps"
dry_run_supported=0           # set to 1 in a script whose changes all go through run(), so --dry-run is safe
rerun_hint="Running the script again is safe: what is already done is skipped."

# ── State ────────────────────────────────────────────────────────────────────

assume_yes=0                  # --yes: every question takes its answer from the environment or its default
dry_run=0                     # --dry-run: run() only says what it would do
step_number=0
current_step=""
log_file=""
script_name=""
script_started_at=$SECONDS
failure_reported=0
stopped_by_interrupt=0
admin_rights_keeper_pid=""
spinner_is_showing=0
last_failed_command=""
answer_is_private=0           # set by ask_private(): the answer is not written to the log

# ── Terminal: colours and symbols ────────────────────────────────────────────

# TRINITY_FORCE_TERMINAL=1: a script run by another one (inside trinity-core, through tart exec) has no
# terminal of its own, but its output ends up on the first script's terminal.
if { [ -t 1 ] || [ "${TRINITY_FORCE_TERMINAL:-0}" = "1" ]; } && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-dumb}" != "dumb" ]; then
    screen_is_terminal=1
    style_bold=$'\033[1m'
    style_dim=$'\033[2m'
    style_red=$'\033[31m'
    style_green=$'\033[32m'
    style_yellow=$'\033[33m'
    style_reset=$'\033[0m'
    clear_line=$'\r\033[K'
else
    screen_is_terminal=0
    style_bold="" style_dim="" style_red="" style_green="" style_yellow="" style_reset="" clear_line=""
fi

case "${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in
    *UTF-8* | *utf-8* | *UTF8* | *utf8*)
        symbol_done="✓" symbol_warning="!" symbol_error="✗" symbol_question="?" symbol_arrow="›"
        line_top="╭─" line_side="│" line_bottom="╰─" line_rule="─"
        spinner_frames="⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏"
        ;;
    *)
        symbol_done="ok" symbol_warning="!" symbol_error="x" symbol_question="?" symbol_arrow=">"
        line_top="+-" line_side="|" line_bottom="+-" line_rule="-"
        spinner_frames="| / - \\"
        ;;
esac

# ── Log file ─────────────────────────────────────────────────────────────────

# Writes a line to the log file only (never to the screen), with the time in front, without colours,
# and with the lines of a longer message indented under the first.
log_line() {
    [ -n "$log_file" ] || return 0
    printf '%s  %s\n' "$(date '+%H:%M:%S')" "$*" \
        | sed -e $'s/\033\\[[0-9;]*m//g' -e '2,$s/^/          /' >>"$log_file"
}

# Creates ~/.trinity/logs/setup/<script>-<date>-<time>.log and keeps the newest 20 of each script.
open_log_file() {
    local log_folder="$HOME/.trinity/logs/setup" old_log
    mkdir -p "$log_folder"
    log_file="$log_folder/$script_name-$(date '+%Y%m%d-%H%M%S').log"
    : >"$log_file"
    chmod 600 "$log_file"
    # shellcheck disable=SC2012  # the names have no spaces; ls -t is the simple way to sort by time
    ls -t "$log_folder/$script_name"-*.log 2>/dev/null | tail -n +21 | while read -r old_log; do
        rm -f "$old_log"
    done
    {
        printf 'Trinity %s\n' "$script_name"
        printf 'Started:  %s\n' "$(date)"
        printf 'Version:  %s\n' "$(trinity_version)"
        printf 'User:     %s\n' "$(id -un)"
        printf 'System:   %s\n' "$(describe_system)"
        printf 'Options:  %s\n\n' "${script_options:-none}"
    } >>"$log_file"
}

# TRINITY_VERSION: set by setup-mac.sh for the script it runs inside trinity-core, whose copy has no git history.
trinity_version() {
    if [ -n "${TRINITY_VERSION:-}" ]; then
        printf '%s' "$TRINITY_VERSION"
        return
    fi
    local trinity_folder
    trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
    if [ -f "$HOME/.trinity/installed-version" ]; then
        cat "$HOME/.trinity/installed-version"
    else
        git -C "$trinity_folder" describe --tags --always 2>/dev/null || printf 'unknown'
    fi
}

describe_system() {
    if [ "$(uname -s)" = "Darwin" ]; then
        printf 'macOS %s on %s' "$(sw_vers -productVersion)" "$(sysctl -n hw.model 2>/dev/null || uname -m)"
    else
        printf '%s %s' "$(uname -s)" "$(uname -r)"
    fi
}

# ── Printing ─────────────────────────────────────────────────────────────────

# banner "Title" "One line about what the script does"
banner() {
    local title="$1" description="${2:-}"
    printf '\n  %s%sTrinity%s  %s%s%s\n' "$style_bold" "$style_red" "$style_reset" "$style_bold" "$title" "$style_reset"
    [ -z "$description" ] || printf '  %s%s%s\n' "$style_dim" "$description" "$style_reset"
    printf '  %sVersion %s   Log: %s%s\n' "$style_dim" "$(trinity_version)" "$(short_path "$log_file")" "$style_reset"
}

# step "What this step does"  →  "Step 3 of 9  What this step does"
step() {
    step_number=$((step_number + 1))
    current_step="$*"
    printf '\n  %s%sStep %d of %d%s  %s%s%s\n' \
        "$style_bold" "$style_red" "$step_number" "$total_steps" "$style_reset" "$style_bold" "$*" "$style_reset"
    log_line "── Step $step_number of $total_steps: $*"
}

# A heading without a number, for parts outside the numbered steps.
say() {
    current_step="$*"
    printf '\n  %s%s%s %s%s\n' "$style_bold" "$style_red" "$symbol_arrow" "$*" "$style_reset"
    log_line "── $*"
}

# A plain line under the current step.
note() {
    printf '    %s\n' "$*"
    log_line "   $*"
}

# Something that worked or is already right.
success() {
    printf '    %s%s%s %s\n' "$style_green" "$symbol_done" "$style_reset" "$*"
    log_line " ok $*"
}

# Something worth knowing that does not stop the script. Lines after the first are indented under it.
warn() {
    local first_line rest
    first_line="${1%%$'\n'*}"
    printf '    %s%s %s%s\n' "$style_yellow$style_bold" "$symbol_warning" "$first_line" "$style_reset"
    if [ "$first_line" != "$1" ]; then
        rest="${1#*$'\n'}"
        printf '%s\n' "$rest" | sed -e 's/^ *//' -e 's/^/      /'
    fi
    log_line "  ! $1"
}

# Stops the script with a message saying what went wrong and, on the following lines, what to do.
fail() {
    stop_spinner
    local first_line rest
    first_line="${1%%$'\n'*}"
    printf '\n    %s%s %s%s\n' "$style_red$style_bold" "$symbol_error" "$first_line" "$style_reset" >&2
    if [ "$first_line" != "$1" ]; then
        rest="${1#*$'\n'}"
        printf '%s\n' "$rest" | sed -e 's/^ *//' -e 's/^/      /' >&2
    fi
    log_line "ERROR $1"
    failure_reported=1
    # 3 means "already explained": fail may run inside $(…), where failure_reported does not reach the script.
    exit 3
}

# A box of names and values, for the summary at the end:
#   summary_start "What IT needs to know"; summary_row "Name" "trinity-mac-1"; summary_end
summary_start() {
    printf '\n  %s%s %s%s %s\n' "$style_dim" "$line_top" "$style_reset$style_bold" "$1" "$style_reset"
    log_line "── $1"
}
summary_row() {
    printf '  %s%s%s %-26s %s\n' "$style_dim" "$line_side" "$style_reset" "$1" "$2"
    log_line "   $1: $2"
}
# Like summary_row, for a value people need to see but the log must not keep (a join code, a setup link).
summary_row_private() {
    printf '  %s%s%s %-26s %s\n' "$style_dim" "$line_side" "$style_reset" "$1" "$2"
    log_line "   $1: (shown on screen, not logged)"
}
summary_text() {
    printf '  %s%s%s %s\n' "$style_dim" "$line_side" "$style_reset" "$*"
    log_line "   $*"
}
summary_end() {
    printf '  %s%s%s%s\n' "$style_dim" "$line_bottom" "$line_rule$line_rule$line_rule$line_rule$line_rule$line_rule" "$style_reset"
}

# 75 → "1m 15s", 8 → "8s"
format_duration() {
    local seconds="$1"
    if [ "$seconds" -ge 60 ]; then
        printf '%dm %02ds' $((seconds / 60)) $((seconds % 60))
    else
        printf '%ds' "$seconds"
    fi
}

# The last line of a script: how long it took and where the log is.
finish() {
    printf '\n  %s%s%s %sFinished in %s.%s %sLog: %s%s\n\n' \
        "$style_green$style_bold" "$symbol_done" "$style_reset" "$style_bold" \
        "$(format_duration $((SECONDS - script_started_at)))" "$style_reset" \
        "$style_dim" "$(short_path "$log_file")" "$style_reset"
    log_line "Finished after $(format_duration $((SECONDS - script_started_at)))"
}

# /Users/panda/.trinity/x → ~/.trinity/x
short_path() {
    local home_marker="~"
    case "$1" in
        "$HOME"/*) printf '%s%s' "$home_marker" "${1#"$HOME"}" ;;
        *) printf '%s' "$1" ;;
    esac
}

# ── Spinner ──────────────────────────────────────────────────────────────────

spinner_frame_number=0
# show_spinner "What is happening" seconds_so_far
show_spinner() {
    [ "$screen_is_terminal" -eq 1 ] || return 0
    # shellcheck disable=SC2086  # split the frames on purpose
    set -- "$1" "$2" $spinner_frames
    local description="$1" seconds="$2" frame_count=$(($# - 2)) frame_index
    frame_index=$((spinner_frame_number % frame_count + 3))
    spinner_frame_number=$((spinner_frame_number + 1))
    printf '%s    %s%s%s %s %s%s%s' "$clear_line" "$style_red" "${!frame_index}" "$style_reset" \
        "$description" "$style_dim" "$(format_duration "$seconds")" "$style_reset"
    spinner_is_showing=1
}

stop_spinner() {
    [ "$spinner_is_showing" -eq 1 ] || return 0
    printf '%s' "$clear_line"
    spinner_is_showing=0
}

# ── Running commands ─────────────────────────────────────────────────────────
#
# Never call run or try as a condition (run … || …, if run …, run … && …). Bash then switches set -e off
# inside the command for good, so a function that fails halfway goes on and reports success. Instead:
#
#   run "Doing X" command …                                  a failure stops the script, showing the output
#   failure_message="What to do now" run "Doing X" …         …with this message
#   on_failure=put_things_back run "Doing X" …               …after calling this function to clean up
#   try "Doing X" command …                                  a failure is only a yellow warning…
#   failure_message="Do it by hand: …" try "Doing X" …       …followed by this one
#   if [ "$try_succeeded" -eq 1 ]; then …                    what try left behind
#
# A prefix such as failure_message="…" holds for that one call only.
# Never pass a password as an argument: the command line goes to the log file.

try_succeeded=1

# Stops with a clear message when run or try was called as a condition (see above). A subshell started
# from inside a condition keeps set -e off, so its "false" does not end it.
refuse_call_as_condition() {
    local probe_status=0
    ( false; exit 7 ) &
    wait $! || probe_status=$?
    if [ "$probe_status" -eq 7 ]; then
        printf '\n%s%s Script error: %s "%s" was called as a condition (with ||, && or if).%s\n' \
            "$style_red$style_bold" "$symbol_error" "$1" "$2" "$style_reset" >&2
        printf '  Use failure_message=… or on_failure=… instead; see "Running commands" in setup/lib/common.sh.\n' >&2
        log_line "SCRIPT ERROR: $1 \"$2\" called as a condition"
        failure_reported=1
        exit 70
    fi
}

# Runs the command with a spinner and its output in the log, shows ✓, ✗ or ! (warning_only=1), and leaves
# its exit status in command_exit_status. Called only by run and try.
run_with_spinner() {
    local warning_only="$1" description="$2"
    shift 2
    command_exit_status=0
    log_line "  \$ $*"
    if [ "$dry_run" -eq 1 ]; then
        printf '    %s%s skipped (dry run):%s %s\n' "$style_dim" "$symbol_arrow" "$style_reset" "$description"
        return 0
    fi

    local output_file started_at=$SECONDS command_pid
    output_file="$(mktemp "${TMPDIR:-/tmp}/trinity-run.XXXXXX")"
    # Started as a statement of its own, not inside a condition, so set -e holds inside the command.
    "$@" >"$output_file" 2>&1 </dev/null &
    command_pid=$!
    while kill -0 "$command_pid" 2>/dev/null; do
        show_spinner "$description" $((SECONDS - started_at))
        sleep 0.1
    done
    wait "$command_pid" || command_exit_status=$?
    stop_spinner

    sed 's/^/     | /' "$output_file" >>"${log_file:-/dev/null}"
    local took=$((SECONDS - started_at)) took_text=""
    [ "$took" -lt 3 ] || took_text=" $style_dim($(format_duration "$took"))$style_reset"
    if [ "$command_exit_status" -eq 0 ]; then
        printf '    %s%s%s %s%s\n' "$style_green" "$symbol_done" "$style_reset" "$description" "$took_text"
        log_line " ok $description"
    elif [ "$warning_only" -eq 1 ]; then
        printf '    %s%s %s: did not work%s\n' "$style_yellow$style_bold" "$symbol_warning" "$description" "$style_reset"
        if [ -s "$output_file" ]; then
            tail -n 4 "$output_file" | sed "s/^/      $style_dim| /;s/\$/$style_reset/"
        fi
        log_line "DID NOT WORK ($command_exit_status) $description"
    else
        printf '    %s%s %s%s\n' "$style_red$style_bold" "$symbol_error" "$description" "$style_reset" >&2
        if [ -s "$output_file" ]; then
            tail -n 12 "$output_file" | sed "s/^/      $style_dim| /;s/\$/$style_reset/" >&2
        fi
        log_line "FAILED ($command_exit_status) $description"
    fi
    rm -f "$output_file"
}

# run "What it does" command arguments…  See "Running commands" above.
run() {
    refuse_call_as_condition run "$1"
    run_with_spinner 0 "$@"
    [ "$command_exit_status" -ne 0 ] || return 0
    last_failed_command="$1"
    if [ -n "${on_failure:-}" ]; then
        local cleanup="$on_failure"
        on_failure=""
        "$cleanup"
    fi
    [ -z "${failure_message:-}" ] || fail "$failure_message"
    exit "$command_exit_status"
}

# try "What it does" command arguments…  See "Running commands" above.
try() {
    refuse_call_as_condition try "$1"
    run_with_spinner 1 "$@"
    if [ "$command_exit_status" -eq 0 ]; then
        try_succeeded=1
    else
        try_succeeded=0
        [ -z "${failure_message:-}" ] || warn "$failure_message"
    fi
}

# run_in_view "What it does" program arguments…  For a program whose own output people should see as it
# happens (a download with its progress, an installer that asks questions, another setup script): the
# output stays on the screen instead of going to the log; the log gets the command, how long and how it ended.
# Only for programs, not functions of this script (it runs them in the foreground, inside a condition).
# Like run, a failure stops the script; failure_message="…" and on_failure=… work the same way.
run_in_view() {
    refuse_call_as_condition run_in_view "$1"
    local description="$1" started_at=$SECONDS exit_status=0
    shift
    log_line "  \$ $* (output on screen only)"
    printf '    %s%s%s %s\n' "$style_red" "$symbol_arrow" "$style_reset" "$description"
    "$@" || exit_status=$?
    local took_text="$style_dim($(format_duration $((SECONDS - started_at))))$style_reset"
    if [ "$exit_status" -eq 0 ]; then
        printf '    %s%s%s %s %s\n' "$style_green" "$symbol_done" "$style_reset" "$description" "$took_text"
        log_line " ok $description"
        return 0
    fi
    printf '    %s%s %s%s\n' "$style_red$style_bold" "$symbol_error" "$description" "$style_reset" >&2
    log_line "FAILED ($exit_status) $description"
    last_failed_command="$description"
    if [ -n "${on_failure:-}" ]; then
        local cleanup="$on_failure"
        on_failure=""
        "$cleanup"
    fi
    [ -z "${failure_message:-}" ] || fail "$failure_message"
    exit "$exit_status"
}

# wait_until "What it waits for" seconds command arguments…
# Runs the command every 2 seconds until it succeeds, with a spinner and the time so far.
# Returns 1 when it has not succeeded within the given seconds.
wait_until() {
    local description="$1" timeout_in_seconds="$2" started_at=$SECONDS elapsed next_try_at=$SECONDS
    shift 2
    log_line "  waiting (at most ${timeout_in_seconds}s): $description"
    while :; do
        elapsed=$((SECONDS - started_at))
        if [ "$SECONDS" -ge "$next_try_at" ]; then
            if "$@" >/dev/null 2>&1; then
                break
            fi
            next_try_at=$((SECONDS + 2))
        fi
        if [ "$elapsed" -ge "$timeout_in_seconds" ]; then
            stop_spinner
            printf '    %s%s %s: no answer after %s%s\n' "$style_yellow$style_bold" "$symbol_warning" \
                "$description" "$(format_duration "$elapsed")" "$style_reset"
            log_line "  gave up waiting after ${elapsed}s: $description"
            return 1
        fi
        show_spinner "$description" "$elapsed"
        sleep 0.2
    done
    stop_spinner
    success "$description $style_dim($(format_duration $((SECONDS - started_at))))$style_reset"
}

# ── Questions ────────────────────────────────────────────────────────────────

# answer="$(ask "Question" "default" [ENVIRONMENT_VARIABLE])"
# The answer comes from the environment variable when it is set, else from the person, else the default.
# With --yes (or when there is no terminal to ask on) the default is taken; with no default that stops the script.
ask() {
    local question="$1" default="${2:-}" variable_name="${3:-}" answer=""
    if [ -n "$variable_name" ] && [ -n "${!variable_name:-}" ]; then
        answer="${!variable_name}"
        printf '    %s%s%s %s %s%s%s\n' "$style_red" "$symbol_question" "$style_reset" "$question" \
            "$style_bold" "$answer" "$style_reset" >&2
        log_line "  ? $question → $(loggable_answer "$answer") (from $variable_name)"
        printf '%s' "$answer"
        return 0
    fi
    if [ "$assume_yes" -eq 1 ]; then
        if [ -z "$default" ]; then
            local hint=""
            [ -z "$variable_name" ] || hint=" Set $variable_name."
            fail "\"$question\" has no default answer, so it cannot be skipped with --yes.$hint"
        fi
        printf '    %s%s%s %s %s%s%s\n' "$style_red" "$symbol_question" "$style_reset" "$question" \
            "$style_bold" "$default" "$style_reset" >&2
        log_line "  ? $question → $(loggable_answer "$default") (default, --yes)"
        printf '%s' "$default"
        return 0
    fi
    local prompt="    $style_red$symbol_question$style_reset $question"
    [ -z "$default" ] || prompt="$prompt $style_dim[$default]$style_reset"
    read -r -p "$prompt: " answer || true
    answer="${answer:-$default}"
    log_line "  ? $question → $(loggable_answer "$answer")"
    printf '%s' "$answer"
}

loggable_answer() {
    if [ "$answer_is_private" -eq 1 ] && [ -n "$1" ]; then printf '(not logged)'; else printf '%s' "${1:-(empty)}"; fi
}

# answer="$(ask_private "Question" "default" [ENVIRONMENT_VARIABLE])"  Like ask, shown while typing (it is
# copied in, such as a join code) but never written to the log.
ask_private() {
    answer_is_private=1
    ask "$@"
}

# ask_yes_or_no "Question" "yes|no" [ENVIRONMENT_VARIABLE]  → succeeds for yes.
ask_yes_or_no() {
    local answer
    while :; do
        answer="$(ask "$1 (yes/no)" "$2" "${3:-}")"
        case "$answer" in
            y | yes | Y | Yes | YES) return 0 ;;
            n | no | N | No | NO) return 1 ;;
        esac
        # From an environment variable or --yes a wrong answer would ask forever.
        [ "$assume_yes" -eq 0 ] && { [ -z "${3:-}" ] || [ -z "${!3:-}" ]; } \
            || fail "\"$answer\" is not yes or no${3:+ (from $3)}."
        note "Please answer yes or no."
    done
}

# answer="$(ask_secret "Question")"  Not shown while typing, and never written to the log.
ask_secret() {
    local question="$1" answer=""
    [ "$assume_yes" -eq 0 ] || fail "\"$question\" needs someone to type it, so it cannot be answered with --yes."
    read -r -s -p "    $style_red$symbol_question$style_reset $question $style_dim(not shown while typing)$style_reset: " answer || true
    printf '\n' >&2
    log_line "  ? $question → (not logged)"
    printf '%s' "$answer"
}

# ── Admin rights ─────────────────────────────────────────────────────────────

# Asks for this user's password once, with a prompt that says whose password it is, and keeps admin
# rights until the script ends, so sudo does not stop to ask again halfway through (or behind a spinner).
keep_admin_rights() {
    [ -z "$admin_rights_keeper_pid" ] || return 0
    local this_user
    this_user="$(id -un)"
    if [ "$assume_yes" -eq 1 ] && ! sudo -n true 2>/dev/null; then
        fail "Admin rights are needed, and with --yes there is no one to type the password.
Run \"sudo -v\" first, then this script within 5 minutes."
    fi
    export SUDO_PROMPT="    $symbol_question Password for $this_user (your login password on this Mac): "
    if ! sudo -n true 2>/dev/null; then
        note "Admin rights are needed for the system settings; macOS asks for the password once."
    fi
    sudo -v || fail "$this_user needs to be an admin of this Mac.
System Settings › Users & Groups › $this_user › Allow this user to administer this computer."
    log_line "  admin rights granted"
    # Renews the admin rights every minute until this script ends.
    ( while kill -0 "$$" 2>/dev/null; do sudo -n -v 2>/dev/null; sleep 60; done ) >/dev/null 2>&1 &
    admin_rights_keeper_pid=$!
}

# ── Options ──────────────────────────────────────────────────────────────────

# handle_common_option "$1"  → succeeds when it was one of the options every script knows.
# Scripts call it from their own option loop; --help calls the script's own show_usage.
handle_common_option() {
    case "$1" in
        -h | --help) show_usage; exit 0 ;;
        -y | --yes) assume_yes=1 ;;
        --dry-run)
            [ "$dry_run_supported" -eq 1 ] || reject_arguments "This script has no --dry-run: its steps depend on each other."
            dry_run=1
            ;;
        *) return 1 ;;
    esac
}

# ── Start and stop ───────────────────────────────────────────────────────────

# reject_arguments "What is wrong"  For a wrong command line: says so with the usage, before any log exists.
reject_arguments() {
    printf '%s%s %s%s\n\n' "$style_red$style_bold" "$symbol_error" "$1" "$style_reset" >&2
    show_usage >&2
    exit 2
}

on_error() {
    last_failed_command="${last_failed_command:-$BASH_COMMAND}"
}

on_interrupt() {
    stopped_by_interrupt=1
    exit 130
}

on_exit() {
    local exit_status=$?
    stop_spinner
    if [ -n "$admin_rights_keeper_pid" ]; then
        kill "$admin_rights_keeper_pid" 2>/dev/null || true
    fi
    [ "$exit_status" -ne 0 ] || return 0
    [ "$exit_status" -ne 3 ] || failure_reported=1

    local where=""
    [ -z "$current_step" ] || where=" during \"$current_step\""
    if [ "$stopped_by_interrupt" -eq 1 ]; then
        printf '\n\n    %s%s Stopped%s.%s\n' "$style_yellow$style_bold" "$symbol_warning" "$where" "$style_reset" >&2
        log_line "Stopped by Ctrl-C$where"
    elif [ "$failure_reported" -eq 0 ]; then
        printf '\n    %s%s Stopped%s.%s\n' "$style_red$style_bold" "$symbol_error" "$where" "$style_reset" >&2
        [ -z "$last_failed_command" ] || printf '      This failed: %s\n' "$last_failed_command" >&2
        log_line "Stopped$where (exit $exit_status). Last failure: ${last_failed_command:-unknown}"
    fi
    [ -z "$log_file" ] || printf '      Full log: %s\n' "$(short_path "$log_file")" >&2
    printf '      %s\n\n' "$rerun_hint" >&2
}

# start_script "script name" "Title" "One line about it" "$@"
# Reads the common options, opens the log file, sets up stopping cleanly, and prints the banner.
# The script's own arguments are left in the array script_arguments. A script that takes some defines
# check_script_arguments, which runs before anything is printed and stops on a wrong one (with
# reject_arguments); without it, any argument other than the common options is refused.
start_script() {
    script_name="$1"
    local title="$2" description="$3"
    shift 3
    script_options="$*"
    script_arguments=()
    local argument
    for argument in "$@"; do
        handle_common_option "$argument" || script_arguments+=("$argument")
    done
    if declare -F check_script_arguments >/dev/null; then
        check_script_arguments ${script_arguments[@]+"${script_arguments[@]}"}
    elif [ "${#script_arguments[@]}" -gt 0 ]; then
        reject_arguments "Unknown option: ${script_arguments[0]}"
    fi
    # Nobody at a terminal to answer: take the defaults, as with --yes.
    if [ ! -t 0 ] && [ "$assume_yes" -eq 0 ]; then
        assume_yes=1
    fi

    open_log_file
    trap on_exit EXIT
    trap on_interrupt INT TERM
    set -o errtrace
    trap on_error ERR
    # Run by another setup script (TRINITY_NESTED=1): that one already showed the banner.
    if [ "${TRINITY_NESTED:-0}" = "1" ]; then
        printf '    %s%s%s\n' "$style_dim" "Log inside: $(short_path "$log_file")" "$style_reset"
    else
        banner "$title" "$description"
    fi
    [ "$dry_run" -eq 0 ] || warn "Dry run: nothing is changed, the script only says what it would do."
    [ "$assume_yes" -eq 0 ] || note "${style_dim}Answering every question with its default (--yes or no terminal).$style_reset"
}
