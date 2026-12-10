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

# shellcheck source=lib/common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
backup_folder="$HOME/.trinity/backups"
log_folder="$HOME/.trinity/logs"
core_virtual_machine_name="trinity-core"
core_deploy_folder="/opt/trinity/deploy"
backups_to_keep=30
schedule_label="com.trinity.database-backup"
# Copies on the other Macs (set up by setup-mac.sh): Mac #1's copying key, and its node-agent's settings,
# whose agent token asks the backend where the other Macs are.
backup_copy_folder="$HOME/.trinity/backup-copy"
backup_copy_key="$backup_copy_folder/id_ed25519"
node_agent_settings_file="$HOME/.trinity/node-agent/.env"
copied_to=""

export PATH="/opt/homebrew/bin:$PATH"

show_usage() {
    cat <<'USAGE'
Backs up and restores Trinity's database. Run it on Mac #1, which runs trinity-core.

Usage: setup/database-backup.sh COMMAND [options]

  backup [reason]   Saves the database now, for example: backup before-update
  list              Shows the saved backups, newest first
  restore FILE      Puts the database back as it was in FILE (asks first)
  schedule          Makes a backup every night at 03:00 (setup-mac.sh core does this)

Options:
      --leave-services-stopped   restore only: for update.sh going back to an older version
      --dry-run                  Say what it would do, and change nothing.
  -y, --yes                      Answer every question with its default. A restore then needs
                                 TRINITY_CONFIRM_RESTORE=restore as well.
  -h, --help                     Show this help.

Backups are kept in ~/.trinity/backups (the newest 30). Logs: ~/.trinity/logs/setup/
USAGE
}

command_name=""
command_argument=""
leave_services_stopped=0
check_script_arguments() {
    local argument
    for argument in "$@"; do
        case "$argument" in
            --leave-services-stopped) leave_services_stopped=1 ;;
            -*) reject_arguments "Unknown option: $argument" ;;
            *)
                if [ -z "$command_name" ]; then
                    command_name="$argument"
                elif [ -z "$command_argument" ]; then
                    command_argument="$argument"
                else
                    reject_arguments "Too many arguments: $argument"
                fi
                ;;
        esac
    done
    case "$command_name" in
        backup | restore) ;;
        list | schedule) [ -z "$command_argument" ] || reject_arguments "$command_name takes nothing more: $command_argument" ;;
        "") reject_arguments "Say what to do: backup, list, restore or schedule." ;;
        *) reject_arguments "Unknown command: $command_name" ;;
    esac
    [ "$leave_services_stopped" -eq 0 ] || [ "$command_name" = "restore" ] \
        || reject_arguments "--leave-services-stopped is only for restore."
}

# Runs docker compose inside trinity-core, in the folder setup-mac.sh copied Trinity to.
core_compose() {
    tart exec -i "$core_virtual_machine_name" sudo docker compose --project-directory "$core_deploy_folder" \
        --file "$core_deploy_folder/docker-compose.yml" "$@"
}

check_trinity_core() {
    say "Checking trinity-core"
    command -v tart >/dev/null || fail "Tart is not installed. Run this on Mac #1, which runs trinity-core."
    tart exec "$core_virtual_machine_name" true 2>/dev/null \
        || fail "$core_virtual_machine_name is not running on this Mac.
This must be Mac #1, and the VM must be started (launchctl kickstart gui/$(id -u)/com.trinity.core-vm)."
    success "$core_virtual_machine_name is running"
}

file_size() {
    du -h "$1" | cut -f1 | tr -d ' '
}

count_backups() {
    # shellcheck disable=SC2012  # only counting
    ls -1 "$backup_folder"/trinity-*.dump 2>/dev/null | wc -l | tr -d ' '
}

# ── backup ───────────────────────────────────────────────────────────────────

# --create: the backup also holds the database itself and its settings, so restore can rebuild it whole.
# Custom format (-Fc): compressed, and pg_restore can check it and restore it.
dump_database_to() {
    core_compose exec -T postgres pg_dump --username postgres --format custom --create trinity >"$1"
}

# A backup that cannot be read is worse than none: check it now, not on the day it is needed.
check_backup_can_be_read() {
    core_compose exec -T postgres pg_restore --list <"$1" >/dev/null
}

save_core_settings_to() {
    (umask 077; tart exec "$core_virtual_machine_name" sudo cat "$core_deploy_folder/.env" >"$1")
}

remove_unfinished_backup() {
    rm -f "$made_backup_file"
}

# make_backup reason  Sets made_backup_file.
make_backup() {
    local reason="$1" timestamp environment_file
    [[ "$reason" =~ ^[a-z0-9.-]+$ ]] || fail "The reason may only have lowercase letters, numbers, dots and dashes."
    timestamp="$(date +%Y-%m-%d-%H%M%S)"
    made_backup_file="$backup_folder/trinity-$timestamp-$reason.dump"
    environment_file="$backup_folder/trinity-$timestamp-$reason.env"
    if [ "$dry_run" -eq 0 ]; then
        mkdir -p "$backup_folder"
        chmod 700 "$backup_folder"
    fi

    on_failure=remove_unfinished_backup failure_message="The backup failed; nothing was saved." \
        run "Saving the database ($reason)" dump_database_to "$made_backup_file"
    on_failure=remove_unfinished_backup failure_message="The backup was written but cannot be read back, so it was removed." \
        run "Checking the backup can be read back" check_backup_can_be_read "$made_backup_file"
    run "Saving trinity-core's passwords and keys with it" save_core_settings_to "$environment_file"
    [ "$dry_run" -eq 1 ] || chmod 600 "$made_backup_file" "$environment_file"
    remove_old_backups
    copy_backup_to_other_macs "$made_backup_file"
}

remove_old_backups() {
    local old_backups=() old_backup
    # Newest first; everything after the first $backups_to_keep goes, with its .env file.
    while IFS= read -r old_backup; do
        old_backups+=("$old_backup")
    done < <(ls -1t "$backup_folder"/trinity-*.dump 2>/dev/null | tail -n +$((backups_to_keep + 1)))
    [ "${#old_backups[@]}" -gt 0 ] || return 0
    for old_backup in "${old_backups[@]}"; do
        run "Removing the old backup $(basename "$old_backup")" rm -f "$old_backup" "${old_backup%.dump}.env"
    done
}

back_up_now() {
    local reason="$1"
    check_trinity_core
    say "Backing up the database"
    make_backup "$reason"
    [ "$dry_run" -eq 0 ] || return 0
    summary_start "Backup saved"
    summary_row "Database" "$(short_path "$made_backup_file") ($(file_size "$made_backup_file"))"
    summary_row "Passwords and keys" "$(short_path "${made_backup_file%.dump}.env")"
    summary_row "Backups kept" "$(count_backups) of at most $backups_to_keep"
    summary_row "Copies on" "${copied_to:-this Mac only}"
    summary_end
    [ -n "$copied_to" ] \
        || note "Until another Mac joins, copy $(short_path "$backup_folder") somewhere else now and then (a dead disk loses it)."
}

# ── copies on the other Macs ─────────────────────────────────────────────────

node_agent_setting() {
    sed -n "s/^$1=//p" "$node_agent_settings_file" 2>/dev/null
}

# Asks the backend (with this Mac's agent token) which other Macs keep copies. Not through run: it sends the token.
fetch_backup_copy_plan() {
    local plan_file="$1" backend_url node_id agent_token
    backend_url="$(node_agent_setting BACKEND_URL)"
    node_id="$(node_agent_setting NODE_ID)"
    agent_token="$(node_agent_setting AGENT_TOKEN)"
    [ -n "$backend_url" ] && [ -n "$node_id" ] && [ -n "$agent_token" ] || return 1
    curl --fail --silent --max-time 20 --output "$plan_file" \
        --header "Authorization: Bearer $agent_token" "$backend_url/api/nodes/$node_id/backup-copy"
}

# copy_file_to user address file  Sends one file over ssh; the other Mac's receiver saves it under its name.
copy_file_to() {
    ssh -i "$backup_copy_key" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=10 \
        -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$backup_copy_folder/known_hosts" \
        "$1@$2" "$(basename "$3")" <"$3"
}

copy_backup_to() {
    copy_file_to "$1" "$2" "$3"
    copy_file_to "$1" "$2" "${3%.dump}.env"
}

# Copies the backup just made to every other Mac that keeps copies. A Mac that is offline or refuses is
# a warning: the backup itself is safe on this Mac, and the next one is copied again. Sets copied_to.
copy_backup_to_other_macs() {
    local backup_file="$1" plan_file destination_count index name address username is_online
    copied_to=""
    if [ ! -f "$backup_copy_key" ]; then
        note "Kept on this Mac only: it has no backup-copy key (setup/setup-mac.sh core makes one)."
        return
    fi
    plan_file="$(mktemp "${TMPDIR:-/tmp}/trinity-backup-copy.XXXXXX")"
    if ! fetch_backup_copy_plan "$plan_file"; then
        rm -f "$plan_file"
        warn "Could not ask the portal which Macs keep copies, so this backup is on this Mac only.
The next backup tries again."
        return
    fi
    destination_count="$(plutil -extract destinations raw -o - "$plan_file")"
    if [ "$destination_count" -eq 0 ]; then
        note "No other Macs yet: this backup is kept on this Mac only."
    fi
    for ((index = 0; index < destination_count; index++)); do
        name="$(plutil -extract "destinations.$index.name" raw -o - "$plan_file")"
        address="$(plutil -extract "destinations.$index.address" raw -o - "$plan_file")"
        username="$(plutil -extract "destinations.$index.username" raw -o - "$plan_file")"
        is_online="$(plutil -extract "destinations.$index.is_online" raw -o - "$plan_file")"
        if [ "$is_online" != "true" ]; then
            warn "$name is offline, so it gets no copy this time."
            continue
        fi
        failure_message="$name did not take the copy. Check it is on, with Remote Login on (setup-mac-server.sh).
If it was set up again from scratch, its ssh host key changed: remove its line from $(short_path "$backup_copy_folder/known_hosts")." \
            try "Copying it to $name ($address)" copy_backup_to "$username" "$address" "$backup_file"
        [ "$try_succeeded" -eq 0 ] || copied_to="${copied_to:+$copied_to, }$name"
    done
    rm -f "$plan_file"
}

# ── list ─────────────────────────────────────────────────────────────────────

list_backups() {
    if [ "$(count_backups)" -eq 0 ]; then
        note "No backups yet in $(short_path "$backup_folder")."
        return
    fi
    local backup_file
    summary_start "Backups in $(short_path "$backup_folder"), newest first"
    while IFS= read -r backup_file; do
        summary_row "$(file_size "$backup_file")" "$(basename "$backup_file")"
    done < <(ls -1t "$backup_folder"/trinity-*.dump)
    summary_end
    note "Restore one with: setup/database-backup.sh restore FILE"
}

# ── restore ──────────────────────────────────────────────────────────────────

drop_database() {
    core_compose exec -T postgres psql --username postgres --dbname postgres --quiet --set ON_ERROR_STOP=1 \
        --command "DROP DATABASE IF EXISTS trinity WITH (FORCE);"
}

restore_database_from() {
    core_compose exec -T postgres pg_restore --username postgres --dbname postgres --create --exit-on-error <"$1"
}

# --leave-services-stopped is for update.sh going back to an older version: the services running now
# are the newer version, which would change the restored tables to its own. setup-mac.sh core starts
# the older version's services next, and they bring the tables up to date.
restore_backup() {
    local backup_file="$1" answer
    [ -n "$backup_file" ] || fail "Which backup? See: setup/database-backup.sh list"
    [ -f "$backup_file" ] || backup_file="$backup_folder/$backup_file"
    [ -f "$backup_file" ] || fail "No such backup: $1
See: setup/database-backup.sh list"
    total_steps=4
    [ "$leave_services_stopped" -eq 0 ] || total_steps=3
    check_trinity_core

    step "Making sure, and backing up how things are now"
    note "Restoring $(basename "$backup_file") ($(file_size "$backup_file"))."
    warn "Everything changed in Trinity since this backup is lost: new users, instances, settings and logins.
Instances created since then keep running on the Macs, but Trinity no longer knows about them."
    answer="$(ask "Type restore to go on" "" TRINITY_CONFIRM_RESTORE)"
    [ "$answer" = "restore" ] || fail "Nothing was changed."
    # A backup of how things are now, in case this restore was a mistake.
    make_backup "before-restore"
    [ "$dry_run" -eq 1 ] || rerun_hint="To undo: setup/database-backup.sh restore $(basename "$made_backup_file")"

    step "Stopping the services that use the database"
    run "Stopping the backend, the jobs and Supabase Auth" core_compose stop backend celery-worker celery-beat supabase-auth

    step "Replacing the database"
    run "Removing the current database" drop_database
    failure_message="The restore failed. The services are stopped.
To get back to where you were: setup/database-backup.sh restore $(basename "$made_backup_file")" \
        run "Restoring $(basename "$backup_file")" restore_database_from "$backup_file"

    if [ "$leave_services_stopped" -eq 1 ]; then
        success "Restored. The services stay stopped until the update starts them."
        return
    fi
    step "Starting the services again"
    run "Starting the backend, the jobs and Supabase Auth" core_compose start supabase-auth backend celery-worker celery-beat
    # The backup may come from an older version of Trinity: bring its tables up to this version.
    run "Bringing the tables up to this version" core_compose exec -T backend alembic upgrade head
    [ "$dry_run" -eq 0 ] || return 0
    summary_start "Restored"
    summary_row "Trinity is as it was at" "$(basename "$backup_file")"
    summary_row "To undo" "setup/database-backup.sh restore $(basename "$made_backup_file")"
    summary_end
}

# ── schedule ─────────────────────────────────────────────────────────────────

schedule_is_loaded() {
    launchctl print "gui/$(id -u)/$schedule_label" >/dev/null 2>&1
}

schedule_is_gone() {
    ! schedule_is_loaded
}

write_schedule() {
    cat >"$1" <<PLIST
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
PLIST
}

# Loading it again while macOS is still unloading the old one fails ("Bootstrap failed: 5"), so it tries a few times.
load_schedule() {
    local attempt
    for attempt in 1 2 3 4 5; do
        launchctl bootstrap "gui/$(id -u)" "$1" 2>/dev/null && return 0
        sleep 2
    done
    launchctl bootstrap "gui/$(id -u)" "$1"
}

schedule_nightly_backup() {
    local plist_file="$HOME/Library/LaunchAgents/$schedule_label.plist"
    say "Backing up the database every night at 03:00"
    [ "$dry_run" -eq 1 ] || mkdir -p "$log_folder" "$(dirname "$plist_file")"
    run "Writing the schedule" write_schedule "$plist_file"
    if [ "$dry_run" -eq 0 ] && schedule_is_loaded; then
        launchctl bootout "gui/$(id -u)/$schedule_label" 2>/dev/null || true
        wait_until "Unloading the old schedule" 20 schedule_is_gone || true
    fi
    failure_message="macOS would not load the nightly backup. Run this at the Mac itself (not over ssh) and try again." \
        run "Loading it into launchd" load_schedule "$plist_file"
    note "Backups go to $(short_path "$backup_folder"); log: $(short_path "$log_folder/database-backup.log")"
}

# ── Start ────────────────────────────────────────────────────────────────────

dry_run_supported=1
rerun_hint="Running it again is safe."
start_script "database-backup" "Database backup" "Backs up and restores Trinity's database." "$@"
case "$command_name" in
    backup) back_up_now "${command_argument:-manual}" ;;
    list) list_backups ;;
    restore) restore_backup "$command_argument" ;;
    schedule) schedule_nightly_backup ;;
esac
finish
