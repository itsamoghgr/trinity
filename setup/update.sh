#!/usr/bin/env bash
# Updates Trinity on this Mac to a version from GitHub. Run it on every Mac, Mac #1 first, as the user
# who stays logged in there, from the Trinity folder (a git clone of github.com/itsamoghgr/trinity).
#
# On Mac #1 (it runs trinity-core) it first backs up the database, then updates trinity-core
# (portal, backend, database tables) and this Mac's node-agent. On the other Macs it updates the node-agent.
# The portal is down for a few minutes. Running instances keep running, and ssh sessions stay open.
#
# Versions are made on the developer's computer with setup/release.sh.

set -euo pipefail

# shellcheck source=lib/common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
trinity_home="$HOME/.trinity"
installed_version_file="$trinity_home/installed-version"
core_virtual_machine_name="trinity-core"

export PATH="/opt/homebrew/bin:$PATH"

show_usage() {
    cat <<'USAGE'
Updates Trinity on this Mac to a version from GitHub. Mac #1 first, then the other Macs.

Usage: setup/update.sh [VERSION | main] [options]

  (nothing)   The newest version (the newest tag, for example v0.2.0)
  v0.1.0      That version; also the way back to an older one
  main        The newest code on main, before it has a version (for testing)

Options:
      --list     Show the versions there are, and the one installed here.
      --dry-run  Say what the update would do, and change nothing.
  -y, --yes      Answer every question with its default (going back without a database backup is refused).
  -h, --help     Show this help.

On Mac #1 the database is backed up first. Logs: ~/.trinity/logs/setup/
USAGE
}

wanted_version=""
only_list=0
check_script_arguments() {
    local argument
    for argument in "$@"; do
        case "$argument" in
            --list) only_list=1 ;;
            -*) reject_arguments "Unknown option: $argument" ;;
            *)
                [ -z "$wanted_version" ] || reject_arguments "Say one version, not two ($wanted_version and $argument)."
                wanted_version="$argument"
                ;;
        esac
    done
}

git_in_trinity() { git -C "$trinity_folder" "$@"; }

# The version this Mac runs: what the last update installed. Not what the folder holds: a fresh clone
# holds the newest version while the Mac still runs whatever was installed before update.sh existed.
installed_version() {
    if [ -f "$installed_version_file" ]; then
        cat "$installed_version_file"
    else
        echo "unknown"
    fi
}

# Versions are numbered vMAJOR.MINOR.PATCH (v0.1.0). Before that they were named after the day
# (v2026.12.09.4): a Mac may still run one of those, and it counts as older than every numbered version.
is_numbered_version() {
    [[ "$1" =~ ^v([0-9]+)\.[0-9]+\.[0-9]+$ ]] && [ "${BASH_REMATCH[1]}" -lt 1000 ]
}

numbered_versions_newest_first() {
    local tag
    git_in_trinity tag --list 'v*' --sort=-version:refname | while read -r tag; do
        if is_numbered_version "$tag"; then echo "$tag"; fi
    done
}

runs_trinity_core() {
    command -v tart >/dev/null && tart list --format json 2>/dev/null | grep "\"Name\" *: *\"$core_virtual_machine_name\"" >/dev/null
}

newest_backup_matching() {
    # shellcheck disable=SC2012  # backup names have no spaces; ls -t sorts by time
    ls -1t "$trinity_home"/backups/$1 2>/dev/null | head -n 1 || true
}

# ── Checks ───────────────────────────────────────────────────────────────────

check_folder() {
    say "Checking the Trinity folder"
    [ "$(id -u)" -ne 0 ] || fail "Run this as your normal user, not with sudo."
    git_in_trinity rev-parse --git-dir >/dev/null 2>&1 || fail "$trinity_folder is not a git clone.
Get Trinity with: git clone https://github.com/itsamoghgr/trinity.git ~/trinity"
    # Changes made by hand on a Mac would be overwritten or block the update, so they are refused.
    [ -z "$(git_in_trinity status --porcelain --untracked-files=no)" ] || fail "Files in $trinity_folder were changed by hand:
$(git_in_trinity status --short --untracked-files=no)
Make changes on the developer's computer and release them instead.
To drop these: git -C $trinity_folder checkout -- ."
    success "$(short_path "$trinity_folder") is a clean git clone"
    if runs_trinity_core; then
        success "This is Mac #1 (it runs trinity-core)"
    else
        success "This Mac runs the node-agent only"
    fi
}

fetch_versions() {
    step "Getting the versions from GitHub"
    # Fetching changes nothing that is installed, and a dry run needs the versions too: "local" makes
    # run() see dry_run=0 here only.
    local dry_run=0
    failure_message="Could not reach GitHub. Check the internet connection, then run this again." \
        run "Fetching the versions from GitHub" git_in_trinity fetch --quiet --tags --force origin
}

list_versions() {
    local tag installed
    installed="$(installed_version)"
    summary_start "Versions (newest first)"
    numbered_versions_newest_first | head -n 15 | while read -r tag; do
        if [ "$tag" = "$installed" ]; then
            summary_row "$tag" "$(git_in_trinity log -1 --format=%cs "$tag")   $style_green$symbol_done installed here$style_reset"
        else
            summary_row "$tag" "$(git_in_trinity log -1 --format=%cs "$tag")"
        fi
    done
    summary_end
    note "Installed here: $installed"
}

# ── Update ───────────────────────────────────────────────────────────────────

# Going back to an older version: its code does not know the newer database tables, so the database
# must go back too, to the backup made just before that version was replaced. Decided before anything
# changes: sets backup_to_restore, or asks whether to go on without one.
choose_backup_for_older_version() {
    local target_version="$1"
    backup_to_restore="$(newest_backup_matching "trinity-*-before-update-from-$target_version-*.dump")"
    if [ -n "$backup_to_restore" ]; then
        success "The database goes back too, to the backup made when $target_version was replaced:"
        note "$(basename "$backup_to_restore")"
        return
    fi
    warn "There is no backup from when $target_version was replaced.
If the newer version changed the database tables, $target_version will not start. Then restore a
backup from before the update by hand (setup/database-backup.sh list, then restore), and run this again."
    ask_yes_or_no "Go on without restoring the database?" "no" || fail "Nothing was changed."
}

restore_database_for_older_version() {
    local target_version="$1"
    step "Putting the database back as it was with $target_version"
    if [ "$dry_run" -eq 1 ]; then
        run "Restoring $(basename "$backup_to_restore")" true
        return
    fi
    # It asks before it overwrites the database, so it stays on the screen.
    run_in_view "Restoring $(basename "$backup_to_restore")" \
        bash "$trinity_folder/setup/database-backup.sh" restore "$backup_to_restore" --leave-services-stopped
}

update_to() {
    local target_version="$1" current_version is_older=0 is_core=0 backup_file=""
    current_version="$(installed_version)"
    runs_trinity_core && is_core=1

    if [ "$target_version" = "main" ]; then
        target_version="main-$(git_in_trinity rev-parse --short origin/main)"
    else
        git_in_trinity rev-parse --quiet --verify "refs/tags/$target_version" >/dev/null \
            || fail "There is no version $target_version. See: setup/update.sh --list"
        if [ "$target_version" = "$current_version" ]; then
            success "This Mac already runs $target_version. Nothing to do."
            return
        fi
        # Going back only between numbered versions; a dated one (v2026.12.09.4) is always older.
        if is_numbered_version "$current_version" && is_numbered_version "$target_version" \
                && [ "$(printf '%s\n%s\n' "$target_version" "$current_version" | sort -V | head -n 1)" = "$target_version" ]; then
            is_older=1
        fi
    fi
    backup_to_restore=""
    if [ "$is_older" -eq 1 ]; then
        warn "Going back from $current_version to the older $target_version."
        [ "$is_core" -eq 0 ] || choose_backup_for_older_version "$target_version"
    else
        success "Updating from $current_version to $target_version"
    fi

    if [ "$is_core" -eq 1 ]; then
        step "Backing up the database"
        run "Backing up the database before the update" \
            bash "$trinity_folder/setup/database-backup.sh" backup "before-update-from-$current_version-to-${target_version//\//-}"
        [ "$dry_run" -eq 1 ] || backup_file="$(newest_backup_matching "trinity-*.dump")"
    fi

    step "Switching the Trinity folder to $target_version"
    if [[ "$target_version" == main-* ]]; then
        run "Checking out main" checkout_main
    else
        run "Checking out $target_version" git_in_trinity checkout --quiet --detach "$target_version"
    fi
    [ "$dry_run" -eq 1 ] \
        || rerun_hint="The folder holds $target_version now. To finish: setup/update.sh ${1}   To go back: setup/update.sh $current_version"

    [ -z "$backup_to_restore" ] || restore_database_for_older_version "$target_version"

    local what_to_set_up=node
    [ "$is_core" -eq 0 ] || what_to_set_up=core
    step "Updating this Mac (setup-mac.sh $what_to_set_up shows its own steps)"
    if [ "$dry_run" -eq 1 ]; then
        run "Running setup-mac.sh $what_to_set_up from $target_version" true
        return
    fi
    local nested_options=()
    [ "$assume_yes" -eq 0 ] || nested_options+=(--yes)
    TRINITY_NESTED=1 bash "$trinity_folder/setup/setup-mac.sh" "$what_to_set_up" ${nested_options[@]+"${nested_options[@]}"} \
        || fail "setup-mac.sh $what_to_set_up stopped (it says why above).
The folder holds $target_version. Run setup/update.sh ${1} again to finish,
or go back with: setup/update.sh $current_version"

    mkdir -p "$trinity_home"
    printf '%s\n' "$target_version" >"$installed_version_file"

    summary_start "Updated"
    summary_row "This Mac ran" "$current_version"
    summary_row "This Mac runs now" "$target_version"
    [ -z "$backup_file" ] || summary_row "Database backup" "$(short_path "$backup_file")"
    summary_row "To go back" "setup/update.sh $current_version"
    summary_end
    if [ "$is_core" -eq 1 ]; then
        say "Next"
        note "Run setup/update.sh $target_version on the other Macs, if this version changed the node-agent."
    fi
}

checkout_main() {
    git_in_trinity checkout --quiet main
    git_in_trinity pull --quiet --ff-only origin main
}

# ── Start ────────────────────────────────────────────────────────────────────

main() {
    dry_run_supported=1
    total_steps=4
    rerun_hint="This Mac still runs $(installed_version); running the update again is safe."
    start_script "update" "Update" "Updates Trinity on this Mac to a version from GitHub." "$@"
    check_folder

    if [ "$only_list" -eq 1 ]; then
        total_steps=1
        fetch_versions
        list_versions
        return
    fi

    # Steps: versions, backup (Mac #1), folder, database back (going back on Mac #1, with a backup), setup.
    # Counted before the first step; "the newest version" is never older, so it needs no versions for this.
    total_steps=3
    if runs_trinity_core; then
        total_steps=4
        if [ -n "$wanted_version" ] && is_numbered_version "$(installed_version)" && is_numbered_version "$wanted_version" \
                && [ "$wanted_version" != "$(installed_version)" ] \
                && [ "$(printf '%s\n%s\n' "$wanted_version" "$(installed_version)" | sort -V | head -n 1)" = "$wanted_version" ] \
                && [ -n "$(newest_backup_matching "trinity-*-before-update-from-$wanted_version-*.dump")" ]; then
            total_steps=5
        fi
    fi
    fetch_versions
    if [ -z "$wanted_version" ]; then
        wanted_version="$(numbered_versions_newest_first | head -n 1)"
        [ -n "$wanted_version" ] || fail "There are no versions yet.
Make one with setup/release.sh, or install main: setup/update.sh main"
    fi
    update_to "$wanted_version"
    finish
}

# The update checks out another version of this very file while it runs. Bash reads a script as it goes,
# so everything is inside main, and this one line (read whole before it runs) ends the script.
main "$@"; exit
