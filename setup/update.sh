#!/usr/bin/env bash
# Updates Trinity on this Mac to a version from GitHub. Run it on every Mac, Mac #1 first, as the user
# who stays logged in there, from the Trinity folder (a git clone of github.com/itsamoghgr/trinity).
#
#   setup/update.sh                 The newest version (the newest tag, for example v0.2.0)
#   setup/update.sh v0.1.0          That version; also the way back to an older one
#   setup/update.sh main            The newest code on main, before it has a version (for testing)
#   setup/update.sh --list          Shows the versions there are, and the one installed here
#
# On Mac #1 (it runs trinity-core) it first backs up the database, then updates trinity-core
# (portal, backend, database tables) and this Mac's node-agent. On the other Macs it updates the node-agent.
# The portal is down for a few minutes. Running instances keep running, and ssh sessions stay open.
#
# Versions are made on the developer's computer with setup/release.sh.

set -euo pipefail

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
trinity_home="$HOME/.trinity"
installed_version_file="$trinity_home/installed-version"
core_virtual_machine_name="trinity-core"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
note() { printf '    %s\n' "$*"; }
fail() { printf '\n\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

export PATH="/opt/homebrew/bin:$PATH"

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

newest_version() {
    numbered_versions_newest_first | head -n 1
}

runs_trinity_core() {
    command -v tart >/dev/null && tart list --format json 2>/dev/null | grep -q "\"Name\" *: *\"$core_virtual_machine_name\""
}

check_folder() {
    [ "$(id -u)" -ne 0 ] || fail "Run this as your normal user, not with sudo."
    git_in_trinity rev-parse --git-dir >/dev/null 2>&1 || fail "$trinity_folder is not a git clone.
    Get Trinity with: git clone https://github.com/itsamoghgr/trinity.git ~/trinity"
    # Changes made by hand on a Mac would be overwritten or block the update, so they are refused.
    [ -z "$(git_in_trinity status --porcelain --untracked-files=no)" ] || fail "Files in $trinity_folder were changed by hand:
$(git_in_trinity status --short --untracked-files=no)
    Make changes on the developer's computer and release them instead. To drop these: git -C $trinity_folder checkout -- ."
}

list_versions() {
    say "Versions (newest first)"
    numbered_versions_newest_first | head -n 15 | while read -r tag; do
        note "$tag  $(git_in_trinity log -1 --format=%cs "$tag")"
    done
    note ""
    note "Installed here: $(installed_version)"
}

# Going back to an older version: its code does not know the newer database tables, so the database
# must go back too, to the backup made just before that version was replaced.
restore_database_for_older_version() {
    local target_version="$1" current_version="$2" backup_file
    backup_file="$(ls -1t "$trinity_home"/backups/trinity-*-before-update-from-"$target_version"-*.dump 2>/dev/null | head -n 1 || true)"
    say "Going back from $current_version to $target_version: the database goes back too"
    if [ -n "$backup_file" ]; then
        note "The backup made when $target_version was replaced: $(basename "$backup_file")"
        bash "$trinity_folder/setup/database-backup.sh" restore "$backup_file" --leave-services-stopped
    else
        note "There is no backup from when $target_version was replaced. If the newer version changed the"
        note "database tables, the older version will not start. Then restore a backup from before the"
        note "update by hand (setup/database-backup.sh list, then restore), and run this again."
        read -r -p "Go on without restoring the database? (yes/no) [no]: " answer
        [ "$answer" = "yes" ] || fail "Nothing was changed."
    fi
}

update_to() {
    local target_version="$1" current_version is_older=false
    current_version="$(installed_version)"

    if [ "$target_version" = "main" ]; then
        git_in_trinity checkout --quiet main
        git_in_trinity pull --quiet --ff-only origin main
        target_version="main-$(git_in_trinity rev-parse --short HEAD)"
    else
        git_in_trinity rev-parse --quiet --verify "refs/tags/$target_version" >/dev/null \
            || fail "There is no version $target_version. See: setup/update.sh --list"
        if [ "$target_version" = "$current_version" ]; then
            note "This Mac already runs $target_version. Nothing to do."
            return
        fi
        # Going back only between numbered versions; a dated one (v2026.12.09.4) is always older.
        if is_numbered_version "$current_version" && is_numbered_version "$target_version" \
                && [ "$(printf '%s\n%s\n' "$target_version" "$current_version" | sort -V | head -n 1)" = "$target_version" ]; then
            is_older=true
        fi
    fi

    say "Updating this Mac from $current_version to $target_version"

    if runs_trinity_core; then
        note "This Mac runs trinity-core: backing up the database first."
        bash "$trinity_folder/setup/database-backup.sh" backup "before-update-from-$current_version-to-${target_version//\//-}"
    fi

    [[ "$target_version" == main-* ]] || git_in_trinity checkout --quiet --detach "$target_version"
    note "The Trinity folder now holds $target_version."

    if runs_trinity_core; then
        [ "$is_older" = false ] || restore_database_for_older_version "$target_version" "$current_version"
        say "Updating trinity-core and this Mac's node-agent (setup-mac.sh core)"
        bash "$trinity_folder/setup/setup-mac.sh" core
    else
        say "Updating this Mac's node-agent (setup-mac.sh node)"
        bash "$trinity_folder/setup/setup-mac.sh" node
    fi

    mkdir -p "$trinity_home"
    printf '%s\n' "$target_version" > "$installed_version_file"
    say "This Mac now runs $target_version (it ran $current_version)."
    if runs_trinity_core; then
        note "Next: run setup/update.sh $target_version on the other Macs, if this version changed the node-agent."
    fi
    note "Something wrong? Go back with: setup/update.sh $current_version"
}

# ── Start ────────────────────────────────────────────────────────────────────

main() {
    check_folder
    say "Getting the versions from GitHub"
    git_in_trinity fetch --quiet --tags --force origin

    case "${1:-}" in
        --list) list_versions ;;
        "")
            local newest
            newest="$(newest_version)"
            [ -n "$newest" ] || fail "There are no versions yet. Make one with setup/release.sh, or install main: setup/update.sh main"
            update_to "$newest"
            ;;
        -*) fail "Usage: setup/update.sh [VERSION | main | --list]   (see the top of this file)" ;;
        *) update_to "$1" ;;
    esac
}

# The update checks out another version of this very file while it runs. Bash reads a script as it goes,
# so everything is inside main, and this one line (read whole before it runs) ends the script.
main "$@"; exit
