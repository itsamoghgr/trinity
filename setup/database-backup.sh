#!/usr/bin/env bash
# Backs up and restores Trinity's database. Run it on Mac #1 (the Mac that runs trinity-core), as the
# user who stays logged in there.
#
#   setup/database-backup.sh backup [reason]   Saves the database now, for example: backup before-update
#   setup/database-backup.sh list              Shows the saved backups, newest first
#   setup/database-backup.sh restore FILE      Puts the database back as it was in FILE (asks first)
#   setup/database-backup.sh schedule          Makes a backup every night at 03:00 (setup-mac.sh core does this)
#
# One database holds everything: users, roles, instances, Macs, the audit log, and Supabase Auth's
# logins and 2FA. Backups are kept on this Mac, outside trinity-core, in ~/.trinity/backups, so they
# survive the VM. Each backup also keeps a copy of trinity-core's deploy/.env: without its passwords
# and keys, a backup cannot be used on a new trinity-core. The newest 30 backups are kept.
#
# For safety against a dead disk, copy ~/.trinity/backups somewhere else now and then.

set -euo pipefail

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
backup_folder="$HOME/.trinity/backups"
log_folder="$HOME/.trinity/logs"
core_virtual_machine_name="trinity-core"
core_deploy_folder="/opt/trinity/deploy"
backups_to_keep=30
schedule_label="com.trinity.database-backup"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
note() { printf '    %s\n' "$*"; }
fail() { printf '\n\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

export PATH="/opt/homebrew/bin:$PATH"

# Runs docker compose inside trinity-core, in the folder setup-mac.sh copied Trinity to.
core_compose() {
    tart exec -i "$core_virtual_machine_name" sudo docker compose --project-directory "$core_deploy_folder" \
        --file "$core_deploy_folder/docker-compose.yml" "$@"
}

check_trinity_core() {
    command -v tart >/dev/null || fail "Tart is not installed. Run this on Mac #1, which runs trinity-core."
    tart exec "$core_virtual_machine_name" true 2>/dev/null \
        || fail "$core_virtual_machine_name is not running on this Mac (this must be Mac #1, and the VM must be started)."
}

# ── backup ───────────────────────────────────────────────────────────────────

make_backup() {
    local reason="${1:-manual}" timestamp backup_file environment_file
    [[ "$reason" =~ ^[a-z0-9.-]+$ ]] || fail "The reason may only have lowercase letters, numbers, dots and dashes."
    check_trinity_core
    mkdir -p "$backup_folder"
    chmod 700 "$backup_folder"
    timestamp="$(date +%Y-%m-%d-%H%M%S)"
    backup_file="$backup_folder/trinity-$timestamp-$reason.dump"
    environment_file="$backup_folder/trinity-$timestamp-$reason.env"

    say "Backing up the database ($reason)"
    # --create: the backup also holds the database itself and its settings, so restore can rebuild it whole.
    # Custom format (-Fc): compressed, and pg_restore can check it and restore it.
    if ! core_compose exec -T postgres pg_dump --username postgres --format custom --create trinity > "$backup_file"; then
        rm -f "$backup_file"
        fail "The backup failed; nothing was saved."
    fi
    # A backup that cannot be read is worse than none: check it now, not on the day it is needed.
    if ! core_compose exec -T postgres pg_restore --list < "$backup_file" >/dev/null; then
        rm -f "$backup_file"
        fail "The backup was written but cannot be read back, so it was removed."
    fi
    (umask 077; tart exec "$core_virtual_machine_name" sudo cat "$core_deploy_folder/.env" > "$environment_file")
    chmod 600 "$backup_file" "$environment_file"
    note "Saved $backup_file ($(du -h "$backup_file" | cut -f1 | tr -d ' '))"
    note "and its passwords and keys in $environment_file"
    remove_old_backups
}

remove_old_backups() {
    local old_backup
    # Newest first; everything after the first $backups_to_keep goes, with its .env file.
    while IFS= read -r old_backup; do
        rm -f "$old_backup" "${old_backup%.dump}.env"
        note "Removed old backup $(basename "$old_backup")"
    done < <(ls -1t "$backup_folder"/trinity-*.dump 2>/dev/null | tail -n +$((backups_to_keep + 1)))
}

# ── list ─────────────────────────────────────────────────────────────────────

list_backups() {
    if ! ls "$backup_folder"/trinity-*.dump >/dev/null 2>&1; then
        note "No backups yet in $backup_folder."
        return
    fi
    say "Backups in $backup_folder, newest first"
    local backup_file
    while IFS= read -r backup_file; do
        printf '    %-60s %6s\n' "$(basename "$backup_file")" "$(du -h "$backup_file" | cut -f1 | tr -d ' ')"
    done < <(ls -1t "$backup_folder"/trinity-*.dump)
}

# ── restore ──────────────────────────────────────────────────────────────────

# The second argument, --leave-services-stopped, is for update.sh going back to an older version: the
# services running now are the newer version, which would change the restored tables to its own.
# setup-mac.sh core starts the older version's services next, and they bring the tables up to date.
restore_backup() {
    local backup_file="${1:-}" leave_services_stopped="${2:-}" answer
    [ -n "$backup_file" ] || fail "Which backup? See: setup/database-backup.sh list"
    [ -f "$backup_file" ] || backup_file="$backup_folder/$backup_file"
    [ -f "$backup_file" ] || fail "No such backup: $1"
    check_trinity_core

    say "Restoring $(basename "$backup_file")"
    note "Everything changed in Trinity since this backup is lost: new users, instances, settings and logins."
    note "Instances created since then keep running on the Macs, but Trinity no longer knows about them."
    read -r -p "Type restore to go on: " answer
    [ "$answer" = "restore" ] || fail "Nothing was changed."

    # A backup of how things are now, in case this restore was a mistake.
    make_backup "before-restore"

    say "Stopping the services that use the database"
    core_compose stop backend celery-worker celery-beat supabase-auth

    say "Replacing the database"
    core_compose exec -T postgres psql --username postgres --dbname postgres --quiet --set ON_ERROR_STOP=1 \
        --command "DROP DATABASE IF EXISTS trinity WITH (FORCE);"
    if ! core_compose exec -T postgres pg_restore --username postgres --dbname postgres --create --exit-on-error \
            < "$backup_file"; then
        fail "The restore failed. The services are stopped. The backup made just before this is the newest one
    in setup/database-backup.sh list: restore that one to get back to where you were."
    fi

    if [ "$leave_services_stopped" = "--leave-services-stopped" ]; then
        say "Restored. The services stay stopped until the update starts them."
        return
    fi
    say "Starting the services again"
    core_compose start supabase-auth backend celery-worker celery-beat
    # The backup may come from an older version of Trinity: bring its tables up to this version.
    core_compose exec -T backend alembic upgrade head
    say "Restored. Trinity is as it was at $(basename "$backup_file")."
}

# ── schedule ─────────────────────────────────────────────────────────────────

schedule_nightly_backup() {
    local plist_file="$HOME/Library/LaunchAgents/$schedule_label.plist"
    mkdir -p "$log_folder" "$(dirname "$plist_file")"
    cat > "$plist_file" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$schedule_label</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>$trinity_folder/setup/database-backup.sh</string>
        <string>backup</string>
        <string>nightly</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>3</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>$log_folder/database-backup.log</string>
    <key>StandardErrorPath</key>
    <string>$log_folder/database-backup.log</string>
</dict>
</plist>
EOF
    # Loading it again while macOS is still unloading the old one fails ("Bootstrap failed: 5"), so wait.
    launchctl bootout "gui/$(id -u)/$schedule_label" 2>/dev/null || true
    local attempt
    for attempt in 1 2 3 4 5 6 7 8 9 10; do
        launchctl print "gui/$(id -u)/$schedule_label" >/dev/null 2>&1 || break
        sleep 1
    done
    for attempt in 1 2 3 4 5; do
        launchctl bootstrap "gui/$(id -u)" "$plist_file" 2>/dev/null && break
        sleep 2
    done
    launchctl print "gui/$(id -u)/$schedule_label" >/dev/null 2>&1 \
        || fail "macOS would not load the nightly backup. Run this at the Mac itself (not over ssh) and try again."
    note "A backup is made every night at 03:00 (log: $log_folder/database-backup.log)."
}

# ── Start ────────────────────────────────────────────────────────────────────

case "${1:-}" in
    backup) make_backup "${2:-manual}" ;;
    list) list_backups ;;
    restore) restore_backup "${2:-}" "${3:-}" ;;
    schedule) schedule_nightly_backup ;;
    *) fail "Usage: setup/database-backup.sh backup [reason] | list | restore FILE | schedule   (see the top of this file)" ;;
esac
