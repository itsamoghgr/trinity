#!/usr/bin/env bash
# Sets up a Mac Studio for Trinity. Run it from the Trinity folder on that Mac, as the user who
# stays logged in on it (not root; it asks for your password when it needs admin rights).
#
#   setup/setup-mac.sh core    Mac #1 only: creates the trinity-core Linux VM and starts the portal,
#                              backend and database inside it, prints the setup link where the first
#                              admin fills in their name, email and password, then does "node" for Mac #1.
#   setup/setup-mac.sh node    Every other Mac: joins Trinity with the join code (Admin › Macs › Add Mac),
#                              installs the node-agent (which creates the instances' VMs) and, when
#                              instances are private, the trinity-jump account that ssh passes through.
#                              Also installs exo, which runs language models once they are switched
#                              on for the Mac in the portal (Admin › Macs), and sets up people's own
#                              accounts on the Mac (ssh to macOS itself), which the node-agent creates.
#
# Order: setup-mac-server.sh on every Mac first, then core on Mac #1, then node on Mac #2 and #3. Both are
# safe to run again, for example to install a newer version of Trinity: a Mac that already joined keeps its place.

set -euo pipefail

# shellcheck source=lib/common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
trinity_home="$HOME/.trinity"
log_folder="$trinity_home/logs"
launch_agents_folder="$HOME/Library/LaunchAgents"

core_virtual_machine_name="trinity-core"
# The base image of trinity-core and of instances (the "Ubuntu 24.04" image in the portal).
ubuntu_image="ghcr.io/cirruslabs/ubuntu:24.04"
core_virtual_machine_image="$ubuntu_image"
core_virtual_machine_cpu_cores=4
core_virtual_machine_memory_in_megabytes=8192
core_virtual_machine_disk_in_gigabytes=80
# Saved by "core", so "node" on Mac #1 can suggest the backend address.
core_address_file="$trinity_home/core-address"
# Saved by "core": the network trinity-core uses, so running it again (an update) does not ask again.
core_network_file="$trinity_home/core-network"

node_agent_folder="$trinity_home/node-agent"
node_agent_port=7070
jump_username="trinity-jump"
jump_keys_command="/usr/local/libexec/trinity-ssh-jump-keys"
jump_keys_settings="/etc/trinity/ssh-jump-keys.env"
jump_sshd_settings="/etc/ssh/sshd_config.d/100-trinity-jump.conf"
# Copying database backups to the other Macs: Mac #1's key, and the program that receives them on every Mac.
backup_copy_folder="$trinity_home/backup-copy"
backup_receiver="$trinity_home/bin/receive-database-backup"

# Language models: exo, pinned to one release. Its DMG is checked against this SHA-256 before anything
# in it is used; a new exo version means changing all three lines (and testing it) in a Trinity release.
exo_version="1.0.71"
exo_download_url="https://github.com/exo-explore/exo/releases/download/v$exo_version/EXO-$exo_version.dmg"
exo_download_sha256="bc81a23ec647a995c5f8237857e749bc3de7ba8ec40f2aab39886c1a04beaac7"
exo_folder="$trinity_home/exo"
# Written by the node-agent (only this user can read it): the cluster key, and where models and the
# Hugging Face token are. The start script reads it.
exo_settings_file="$exo_folder/exo.env"
exo_launch_label="com.trinity.exo"
# exo's API (no login: only this Mac and the other Macs over Thunderbolt may reach it) and the port the
# Macs' exo talk to each other on (encrypted with the cluster key).
exo_api_port=52415
exo_cluster_port=52416
exo_firewall_rules="/etc/pf.anchors/trinity-exo"
exo_firewall_anchor="com.apple/trinity-exo"
exo_firewall_daemon="com.trinity.exo-firewall"
gpu_memory_daemon="com.trinity.gpu-memory"
# People's own accounts on the Mac (ssh to macOS itself, with mac_accounts.use in the portal). The node-agent
# creates, locks and deletes them with this root-owned helper, the one program it may run with sudo. They are
# in this group, with user ids in this range, which the helper, sshd and the firewall rule all go by.
mac_accounts_group="trinity-mac-users"
mac_accounts_first_user_id=2000
mac_accounts_last_user_id=2999
mac_accounts_helper="/usr/local/libexec/trinity-mac-accounts"
mac_accounts_sudo_rule="/etc/sudoers.d/trinity-mac-accounts"
mac_accounts_keys_command="/usr/local/libexec/trinity-mac-account-keys"
mac_accounts_sshd_settings="/etc/ssh/sshd_config.d/110-trinity-mac-accounts.conf"
# Memory the GPU may not take for models, so macOS itself always has room.
memory_kept_for_macos_in_megabytes=8192

show_usage() {
    cat <<'USAGE'
Sets up a Mac for Trinity. Run setup-mac-server.sh on it first.

Usage: setup/setup-mac.sh core|node [options]

  core   Mac #1 only: creates the trinity-core VM with the portal, backend and database,
         then sets Mac #1 up as a node too.
  node   Every other Mac: joins Trinity with the join code (Admin › Macs › Add Mac)
         and installs the node-agent that creates the instances.

Options:
  -y, --yes   Answer every question with its default (or the environment variable below).
  -h, --help  Show this help.

Answers can be given ahead in environment variables:
  TRINITY_CORE_NETWORK       core: en0 (bridged to Ethernet) or nat (only this Mac reaches it)
  TRINITY_PORTAL_ADDRESS     node: the portal address, for example http://192.168.1.50
  TRINITY_JOIN_CODE          node: the join code from Admin › Macs › Add Mac
  TRINITY_INSTANCE_NETWORK   en0 (each instance gets an office address) or private

Safe to run again: a Mac that already joined keeps its place. Logs: ~/.trinity/logs/setup/
USAGE
}

check_script_arguments() {
    local argument
    for argument in "$@"; do
        case "$argument" in
            core | node) ;;
            -*) reject_arguments "Unknown option: $argument" ;;
            *) reject_arguments "Unknown: $argument. Say core (Mac #1) or node (every other Mac)." ;;
        esac
    done
    [ "$#" -eq 1 ] || reject_arguments "Say what to set up, once: core (Mac #1) or node (every other Mac)."
}

# Newer models do not say "MacBook" in hw.model, so a laptop is recognised by its battery.
is_laptop() {
    pmset -g batt | grep InternalBattery >/dev/null
}

core_virtual_machine_exists() {
    tart list --format json 2>/dev/null | grep "\"Name\" *: *\"$core_virtual_machine_name\"" >/dev/null
}

# ── Checks ───────────────────────────────────────────────────────────────────

check_this_mac() {
    local what_to_set_up="$1" macos_version free_gigabytes needed_gigabytes
    say "Checking this Mac"
    [ "$(uname -s)" = "Darwin" ] || fail "This script is for macOS."
    [ "$(uname -m)" = "arm64" ] || fail "Tart needs an Apple silicon Mac (M1 or newer)."
    [ "$(id -u)" -ne 0 ] || fail "Run this as your normal user, not with sudo.
The node-agent and the VMs run in the session of the user who stays logged in; the script asks for admin rights itself."
    macos_version="$(sw_vers -productVersion)"
    [ "${macos_version%%.*}" -ge 13 ] || fail "Tart needs macOS 13 (Ventura) or newer; this Mac has $macos_version."
    success "macOS $macos_version on $(sysctl -n hw.model), user $(id -un)"

    [ -f "$trinity_folder/node-agent/pyproject.toml" ] && [ -d "$trinity_folder/deploy" ] \
        || fail "The Trinity folder at $trinity_folder is incomplete (no node-agent or deploy folder).
Get the whole folder: git clone https://github.com/itsamoghgr/trinity"

    # The Ubuntu image takes about 25 GB; trinity-core's disk grows up to 80 GB more.
    needed_gigabytes=40
    [ "$what_to_set_up" = "node" ] || needed_gigabytes=$((needed_gigabytes + core_virtual_machine_disk_in_gigabytes))
    free_gigabytes="$(df -g "$HOME" | awk 'NR == 2 { print $4 }')"
    if [ "$free_gigabytes" -lt "$needed_gigabytes" ]; then
        warn "Only $free_gigabytes GB free; Trinity needs about $needed_gigabytes GB for itself, plus the instances' disks."
    else
        success "$free_gigabytes GB free on the disk"
    fi

    if curl --silent --head --max-time 10 --output /dev/null https://ghcr.io; then
        success "Internet connection (ghcr.io answers)"
    else
        warn "ghcr.io does not answer. The tools and the Ubuntu image are downloaded from the internet,
so the setup stops if they are not here yet. Check the network, VPN or proxy."
    fi

    keep_admin_rights
    success "Admin rights for $(id -un)"
}

# The server settings come from setup-mac-server.sh. This only checks the ones Trinity cannot do without,
# so a Mac that skipped it is noticed now instead of after the first power failure.
check_server_settings() {
    step "Checking this Mac's server settings (setup/setup-mac-server.sh)"
    if is_laptop; then
        note "This is a laptop (a test setup), so its server settings are not checked."
        return
    fi
    local missing_settings=() missing_setting
    pmset -g | awk '$1 == "sleep" { exit ($2 == 0 ? 0 : 1) }' || missing_settings+=("it may sleep")
    pmset -g | awk '$1 == "autorestart" { exit ($2 == 1 ? 0 : 1) }' || missing_settings+=("it does not start again after a power failure")
    [ "$(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null)" = "$(id -un)" ] \
        || missing_settings+=("it does not log in as $(id -un) by itself")
    if [ "${#missing_settings[@]}" -eq 0 ]; then
        success "Never sleeps, starts again after a power failure, logs in by itself"
        return
    fi
    for missing_setting in "${missing_settings[@]}"; do
        warn "Not set up as a server: $missing_setting."
    done
    note "Run setup/setup-mac-server.sh, which fixes these."
}

# ── Tools ────────────────────────────────────────────────────────────────────

install_tools() {
    step "Installing the tools (Homebrew, Tart, uv)"
    if command -v brew >/dev/null || [ -x /opt/homebrew/bin/brew ]; then
        success "Homebrew is already installed"
    else
        # Its installer asks questions and shows what it does, so it stays on the screen.
        run_in_view "Installing Homebrew" \
            /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    fi
    eval "$(/opt/homebrew/bin/brew shellenv)"

    if command -v tart >/dev/null; then
        success "Tart is already installed ($(tart --version 2>/dev/null || echo "version unknown"))"
    else
        run "Installing Tart" install_tart
    fi
    if command -v uv >/dev/null; then
        success "uv is already installed ($(uv --version 2>/dev/null || echo "version unknown"))"
    else
        run "Installing uv (runs the node-agent with its own Python)" brew install uv
    fi
    mkdir -p "$log_folder" "$launch_agents_folder"
}

# Tart moved from Cirrus Labs to github.com/openai/tart. Homebrew installs only from sources you
# trust, so the script trusts exactly Tart and its network helper softnet, nothing else from there.
install_tart() {
    brew tap openai/tools
    brew trust --formula openai/tools/tart
    brew trust --formula openai/tools/softnet
    brew install openai/tools/tart
}

# Downloads the Ubuntu image unless this Mac already has it.
get_ubuntu_image() {
    # The plain table, not JSON: the JSON writes the name with escaped slashes (ghcr.io\/...).
    if tart list --source oci 2>/dev/null | awk 'NR > 1 { print $2 }' | grep -xF "$ubuntu_image" >/dev/null; then
        success "The Ubuntu image is already here ($ubuntu_image)"
    else
        # Several GB: Tart's own progress stays on the screen.
        run_in_view "Downloading $ubuntu_image (several GB)" tart pull "$ubuntu_image"
    fi
}

# ── launchd ──────────────────────────────────────────────────────────────────

# Whether launchd has the service loaded (running, or waiting to be started again).
launch_agent_is_loaded() {
    launchctl print "gui/$(id -u)/$1" >/dev/null 2>&1
}

launch_agent_is_gone() {
    ! launch_agent_is_loaded "$1"
}

# Loading a service while macOS is still stopping the old one fails with "Bootstrap failed: 5:
# Input/output error", so this tries a few times.
load_launch_agent() {
    local plist_file="$1" attempt
    for attempt in 1 2 3 4 5; do
        launchctl bootstrap "gui/$(id -u)" "$plist_file" 2>/dev/null && return 0
        sleep 3
    done
    launchctl bootstrap "gui/$(id -u)" "$plist_file"
}

# Stops a service and loads it again from its plist. Stopping is not instant (trinity-core shuts its VM
# down first), so this waits until it is gone.
reload_launch_agent() {
    local label="$1" plist_file="$2"
    if launch_agent_is_loaded "$label"; then
        launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
        wait_until "Stopping the old $label" 120 launch_agent_is_gone "$label" \
            || fail "$label did not stop within 2 minutes. See: launchctl print gui/$(id -u)/$label"
    fi
    failure_message="macOS would not start $label.
Over ssh, make sure this user is also logged in at the Mac itself
(setup-mac-server.sh turns on automatic login), then run the script again." \
        run "Starting $label" load_launch_agent "$plist_file"
}

# Writes a launchd agent that starts at login and is restarted whenever it stops, then makes sure it runs.
# Arguments: label, working folder, its log file, what to do when it already runs with the same settings
# (keep: leave it running, such as the trinity-core VM; restart: its program changed, such as the
# node-agent after an update), then the program and its arguments.
install_launch_agent() {
    local label="$1" working_folder="$2" agent_log_file="$3" when_unchanged="$4"
    shift 4
    local plist_file="$launch_agents_folder/$label.plist" new_plist
    new_plist="$(launch_agent_plist "$label" "$working_folder" "$agent_log_file" "$@")"
    if [ -f "$plist_file" ] && [ "$(cat "$plist_file")" = "$new_plist" ] && launch_agent_is_loaded "$label"; then
        if [ "$when_unchanged" = "keep" ]; then
            success "$label already runs with these settings; it keeps running"
        else
            run "Restarting $label" launchctl kickstart -k "gui/$(id -u)/$label"
        fi
        return
    fi
    printf '%s\n' "$new_plist" >"$plist_file"
    reload_launch_agent "$label" "$plist_file"
}

# Prints a launchd agent's plist: started when loaded, restarted whenever it stops. ProcessType Interactive:
# without it launchd throttles the job's CPU and disk a little, and these jobs (the portal's VM, the
# node-agent, exo answering chats) serve people who are waiting.
# Arguments: label, working folder, its log file, the program and its arguments.
launch_agent_plist() {
    local label="$1" working_folder="$2" agent_log_file="$3" program_arguments="" argument
    shift 3
    for argument in "$@"; do
        program_arguments+="        <string>$argument</string>"$'\n'
    done
    cat <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$label</string>
    <key>ProgramArguments</key>
    <array>
$program_arguments    </array>
    <key>WorkingDirectory</key>
    <string>$working_folder</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    </dict>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>ProcessType</key>
    <string>Interactive</string>
    <key>StandardOutPath</key>
    <string>$agent_log_file</string>
    <key>StandardErrorPath</key>
    <string>$agent_log_file</string>
</dict>
</plist>
EOF
}

# ── core: the trinity-core VM with the central services ──────────────────────

# Sets core_ip_address to the address the VM itself reports (asked through tart exec). Not "tart ip":
# it looks the VM's hardware address up in this Mac's ARP table, which can still hold the address of
# an older VM cloned from the same image, so it may give an address the VM does not have.
find_core_ip_address() {
    core_ip_address="$(tart exec "$core_virtual_machine_name" sh -c \
        "ip -4 -o address show scope global | awk '{ print \$4 }' | cut -d/ -f1 | head -n 1" 2>/dev/null)"
    [ -n "$core_ip_address" ]
}

fail_without_network() {
    if [ "$core_network" = "nat" ]; then
        fail "$core_virtual_machine_name has no working network.
Check this Mac's internet connection (and VPN), then run the script again."
    fi
    fail "$core_virtual_machine_name has no working network on $core_network.
Bridging over Wi-Fi often fails: on the Mac Studio use its Ethernet port.
On a laptop, delete $(short_path "$core_network_file"), run the script again and choose nat."
}

# Whether trinity-core can download (Docker and the images come from the internet).
core_can_reach_internet() {
    tart exec "$core_virtual_machine_name" getent hosts ports.ubuntu.com
}

choose_core_network() {
    step "Choosing trinity-core's network"
    if [ -f "$core_network_file" ] && core_virtual_machine_exists; then
        # An update: keep what was chosen at the install. To choose again, delete the file and run core.
        core_network="$(cat "$core_network_file")"
        success "Keeping the network chosen at the install: $core_network"
        return
    fi
    note "en0 (Ethernet, bridged): trinity-core joins the office network directly, so browsers"
    note "  and the other Macs reach it. Use this on the Mac Studio."
    note "nat: only this Mac reaches trinity-core. For a test on one Mac (a laptop)."
    # Laptops are on Wi-Fi, where bridging usually fails, so they suggest nat.
    local suggested_network="en0"
    is_laptop && suggested_network="nat"
    while :; do
        core_network="$(ask "Network for trinity-core: en0 or nat" "$suggested_network" TRINITY_CORE_NETWORK)"
        case "$core_network" in
            nat | en[0-9] | en[0-9][0-9]) break ;;
        esac
        [ "$assume_yes" -eq 0 ] && [ -z "${TRINITY_CORE_NETWORK:-}" ] \
            || fail "\"$core_network\" is not a network: use en0 (or another enN) or nat."
        note "Type a network interface such as en0, or nat."
    done
    mkdir -p "$trinity_home"
    printf '%s\n' "$core_network" >"$core_network_file"
}

create_core_virtual_machine() {
    tart clone "$core_virtual_machine_image" "$core_virtual_machine_name"
    tart set "$core_virtual_machine_name" \
        --cpu "$core_virtual_machine_cpu_cores" \
        --memory "$core_virtual_machine_memory_in_megabytes" \
        --disk-size "$core_virtual_machine_disk_in_gigabytes"
}

# COPYFILE_DISABLE: no macOS ._ files in the copy. deploy/.env is never copied: the VM keeps its own.
copy_trinity_into_core() {
    COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -C "$trinity_folder" -czf - \
        --exclude node_modules --exclude .next --exclude .venv --exclude __pycache__ \
        --exclude .pytest_cache --exclude .env \
        backend frontend deploy db setup \
        | tart exec -i "$core_virtual_machine_name" sudo bash -c \
            'mkdir -p /opt/trinity && tar --warning=no-unknown-keyword -xzf - -C /opt/trinity'
}

# Before changing a trinity-core that already holds Trinity's data, a backup of it (copied to the other Macs too).
back_up_before_changing_core() {
    step "Backing up the database before changing anything"
    if [ "${TRINITY_NESTED:-0}" = "1" ]; then
        success "update.sh made a backup just before"
        return
    fi
    if ! tart exec "$core_virtual_machine_name" sudo test -f /opt/trinity/deploy/.env 2>/dev/null; then
        success "A first install: there is no database to back up yet"
        return
    fi
    failure_message="Could not back up the database, so nothing in $core_virtual_machine_name was changed.
To see why: setup/database-backup.sh backup. Then run this again." \
        run "Backing up the database (and copying it to the other Macs)" \
        bash "$trinity_folder/setup/database-backup.sh" backup before-setup
}

read_core_setting() {
    tart exec "$core_virtual_machine_name" sudo sed -n "s/^$1=//p" /opt/trinity/deploy/.env
}

set_up_core() {
    install_tools
    choose_core_network
    local network_option=""
    [ "$core_network" = "nat" ] || network_option="--net-bridged=$core_network"

    step "Getting the $core_virtual_machine_name VM"
    if core_virtual_machine_exists; then
        success "$core_virtual_machine_name already exists; keeping it and its data"
    else
        get_ubuntu_image
        run "Creating $core_virtual_machine_name ($core_virtual_machine_cpu_cores cores, $((core_virtual_machine_memory_in_megabytes / 1024)) GB memory, $core_virtual_machine_disk_in_gigabytes GB disk)" \
            create_core_virtual_machine
    fi

    step "Starting $core_virtual_machine_name, and again at every login"
    install_launch_agent "com.trinity.core-vm" "$trinity_home" "$log_folder/core-vm.log" keep \
        "$(command -v tart)" run "$core_virtual_machine_name" --no-graphics ${network_option:+"$network_option"}

    step "Waiting for $core_virtual_machine_name to start"
    wait_until "Waiting for Tart's guest agent inside the VM" 180 tart exec "$core_virtual_machine_name" true \
        || fail "tart exec does not work in $core_virtual_machine_name, so the setup cannot continue.
See $(short_path "$log_folder/core-vm.log")."
    core_ip_address=""
    wait_until "Waiting for an address" 180 find_core_ip_address || fail_without_network
    success "Address: $core_ip_address"
    wait_until "Checking its internet connection" 60 core_can_reach_internet || fail_without_network
    [ "$core_network" = "nat" ] || note "Ask IT to reserve $core_ip_address for trinity-core, so it never changes."

    back_up_before_changing_core

    step "Copying Trinity into the VM"
    run "Copying Trinity to /opt/trinity in $core_virtual_machine_name" copy_trinity_into_core

    step "Installing the services inside the VM"
    note "The first time this builds the portal and backend, which takes 10 minutes or more."
    local nested_options=()
    [ "$assume_yes" -eq 0 ] || nested_options+=(--yes)
    failure_message="The services did not start inside $core_virtual_machine_name.
The lines above say why. Its own log is in /root/.trinity/logs/setup/ inside the VM:
tart exec $core_virtual_machine_name sudo ls /root/.trinity/logs/setup/" \
        run_in_view "Installing the services inside $core_virtual_machine_name" \
        tart exec "$core_virtual_machine_name" sudo env \
            TRINITY_NESTED=1 TRINITY_FORCE_TERMINAL="$screen_is_terminal" TRINITY_VERSION="$(trinity_version)" \
            LANG=C.UTF-8 TERM="${TERM:-dumb}" \
            bash /opt/trinity/setup/setup-core-services.sh --site-url "http://$core_ip_address" \
            ${nested_options[@]+"${nested_options[@]}"}

    printf 'http://%s\n' "$core_ip_address" >"$core_address_file"
    local join_code
    join_code="$(read_core_setting NODE_JOIN_CODE)"
    [ -n "$join_code" ] || fail "Could not read the join code from $core_virtual_machine_name (/opt/trinity/deploy/.env)."

    set_up_node "http://$core_ip_address" "$join_code"

    step "Backing up the database every night"
    run "Scheduling a database backup every night at 03:00" bash "$trinity_folder/setup/database-backup.sh" schedule

    print_core_summary "http://$core_ip_address" "$join_code"
}

print_core_summary() {
    local portal_address="$1" join_code="$2" setup_link=""
    if curl --fail --silent --max-time 10 "$portal_address/api/users/first-admin" | grep '"is_needed":true' >/dev/null; then
        setup_link="$portal_address/setup?code=$(read_core_setting FIRST_ADMIN_SETUP_CODE)"
    fi
    summary_start "Trinity is running"
    summary_row "Portal" "$portal_address"
    if [ -n "$setup_link" ]; then
        summary_row_private "First admin (works once)" "$setup_link"
    else
        summary_row "First admin" "already set up: log in at the portal"
    fi
    summary_row_private "Join code for other Macs" "$join_code"
    summary_row "Mac #1" "joined, runs instances too"
    summary_row "Database backups" "every night at 03:00 in $(short_path "$trinity_home/backups")"
    summary_end

    say "Next"
    [ -z "$setup_link" ] || note "1. Open the setup link and fill in your name, email and password: you become the admin."
    note "2. On each other Mac, in the Trinity folder: setup/setup-mac-server.sh, then setup/setup-mac.sh node"
    note "   It asks for the portal address and join code above (also in the portal: Admin › Macs › Add Mac)."
}

# ── Database backup copies between the Macs ─────────────────────────────────
#
# Mac #1 copies every database backup to the other Macs over ssh, with a key of its own that each other
# Mac lets in for one thing only: dropping backup files into ~/.trinity/backups-from-<mac #1's name>.
# The backend tells each Mac where to copy to and whose key to let in (agent token, not a login).

# The program sshd runs, instead of a shell, when Mac #1 connects with its backup-copy key.
install_backup_receiver() {
    mkdir -p "$(dirname "$backup_receiver")"
    cat >"$backup_receiver" <<'RECEIVER'
#!/bin/bash
# Run by sshd, instead of a shell, when a Mac connects with its database backup-copy key (installed by
# setup-mac.sh, in ~/.ssh/authorized_keys with "restrict,command=…"). It only saves one backup file:
# the sending Mac's name comes from that command, the file name from the ssh command line, the file from stdin.
set -euo pipefail
sender="${1:-}"
file_name="${SSH_ORIGINAL_COMMAND:-}"
[[ "$sender" =~ ^[a-z][a-z0-9-]{0,49}$ ]] || { echo "Refused: unknown sender." >&2; exit 2; }
[[ "$file_name" =~ ^trinity-[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6}-[a-z0-9.-]+\.(dump|env)$ ]] \
    || { echo "Refused: not a backup file name." >&2; exit 2; }
folder="$HOME/.trinity/backups-from-$sender"
mkdir -p "$folder"
chmod 700 "$folder"
umask 077
cat >"$folder/$file_name.partial"
mv "$folder/$file_name.partial" "$folder/$file_name"
# The newest 30 backups are kept, each with its .env file.
ls -1t "$folder"/trinity-*.dump 2>/dev/null | tail -n +31 | while read -r old_backup; do
    rm -f "$old_backup" "${old_backup%.dump}.env"
done
echo "Saved $file_name"
RECEIVER
    chmod 700 "$backup_receiver"
}

create_backup_copy_key() {
    mkdir -p "$backup_copy_folder"
    chmod 700 "$backup_copy_folder"
    ssh-keygen -q -t ed25519 -N "" -C "trinity-backup-copy-from-$(suggest_node_name)" -f "$backup_copy_folder/id_ed25519"
}

# Tells the backend the user this Mac runs as (and on Mac #1 its copying key), and saves the answer
# (where to copy to, whose copies to let in) in the given file. Not through run: it sends the agent token.
send_backup_copy_settings() {
    local backend_url="$1" plan_file="$2" sends_copies="$3" request_body answer_status
    if [ "$sends_copies" = "yes" ]; then
        request_body="$(printf '{"username": "%s", "public_key": "%s"}' "$(id -un)" "$(cat "$backup_copy_folder/id_ed25519.pub")")"
    else
        request_body="$(printf '{"username": "%s"}' "$(id -un)")"
    fi
    answer_status="$(curl --silent --output "$plan_file" --write-out '%{http_code}' --max-time 20 --request PUT \
        --header "Content-Type: application/json" --header "Authorization: Bearer $agent_token" \
        --data "$request_body" "$backend_url/api/nodes/$node_id/backup-copy")" || true
    log_line "  backup-copy settings answered ${answer_status:-nothing}"
    [ "$answer_status" = "200" ]
}

# Rewrites this user's ~/.ssh/authorized_keys lines for backup copies (and only those) from the plan:
# one restricted line per Mac that sends copies here.
let_in_backup_copies() {
    local plan_file="$1" sender_count index sender_name public_key new_lines="" kept_lines
    local name_pattern='^[a-z][a-z0-9-]{0,49}$'
    local key_pattern='^ssh-ed25519 [A-Za-z0-9+/]+={0,2}( [A-Za-z0-9@._-]*)?$'
    sender_count="$(plutil -extract senders raw -o - "$plan_file")"
    for ((index = 0; index < sender_count; index++)); do
        sender_name="$(plutil -extract "senders.$index.name" raw -o - "$plan_file")"
        public_key="$(plutil -extract "senders.$index.public_key" raw -o - "$plan_file")"
        if [[ ! "$sender_name" =~ $name_pattern ]] || [[ ! "$public_key" =~ $key_pattern ]]; then
            echo "Skipped an odd entry for $sender_name."
            continue
        fi
        new_lines+="restrict,command=\"$backup_receiver $sender_name\" $public_key"$'\n'
    done
    mkdir -p "$HOME/.ssh"
    chmod 700 "$HOME/.ssh"
    touch "$HOME/.ssh/authorized_keys"
    kept_lines="$(grep -vF "command=\"$backup_receiver " "$HOME/.ssh/authorized_keys" || true)"
    (
        umask 077
        { [ -z "$kept_lines" ] || printf '%s\n' "$kept_lines"; printf '%s' "$new_lines"; } >"$HOME/.ssh/authorized_keys.trinity-new"
    )
    mv "$HOME/.ssh/authorized_keys.trinity-new" "$HOME/.ssh/authorized_keys"
    chmod 600 "$HOME/.ssh/authorized_keys"
}

# The names in a list of the plan ("destinations" or "senders"), joined with commas; empty when none.
names_in_plan() {
    local plan_file="$1" list_name="$2" count index names=""
    count="$(plutil -extract "$list_name" raw -o - "$plan_file" 2>/dev/null || echo 0)"
    for ((index = 0; index < count; index++)); do
        names="${names:+$names, }$(plutil -extract "$list_name.$index.name" raw -o - "$plan_file")"
    done
    printf '%s' "$names"
}

# Arguments: the portal address, and "yes" on Mac #1, which sends copies (setup-mac.sh core).
set_up_backup_copies() {
    local backend_url="$1" sends_copies="$2" plan_file destination_names sender_names
    step "Copies of the database backups on the other Macs"
    run "Installing the program that receives backup copies" install_backup_receiver
    if [ "$sends_copies" = "yes" ]; then
        if [ -f "$backup_copy_folder/id_ed25519" ]; then
            success "Mac #1's backup-copy key exists"
        else
            run "Creating the key Mac #1 copies backups with" create_backup_copy_key
        fi
    fi
    plan_file="$(mktemp "${TMPDIR:-/tmp}/trinity-backup-copy.XXXXXX")"
    if ! send_backup_copy_settings "$backend_url" "$plan_file" "$sends_copies"; then
        rm -f "$plan_file"
        warn "The portal did not take the backup-copy settings, so backups are not copied to or from this Mac yet.
Run this script again later; everything else is set up."
        return
    fi
    run "Letting the Macs that send backup copies in (only to drop backup files)" let_in_backup_copies "$plan_file"
    destination_names="$(names_in_plan "$plan_file" destinations)"
    sender_names="$(names_in_plan "$plan_file" senders)"
    rm -f "$plan_file"

    if [ "$sends_copies" = "yes" ]; then
        if [ -n "$destination_names" ]; then
            success "Every backup is also copied to: $destination_names"
        else
            note "No other Macs yet: backups stay on this Mac. Macs that join later get copies by themselves."
        fi
    elif [ -n "$sender_names" ]; then
        success "Keeps copies of the backups of $sender_names in $(short_path "$trinity_home")/backups-from-<name>"
        sudo systemsetup -getremotelogin 2>/dev/null | grep "On" >/dev/null \
            || warn "Remote Login is off, so the copies cannot arrive. Turn it on: setup/setup-mac-server.sh"
    else
        note "No Mac sends backup copies yet (setup-mac.sh core on Mac #1 sets that up)."
    fi
}

# ── node: the node-agent and the trinity-jump account ────────────────────────

# Sets own_ip_address to this Mac's address on the network it reaches the given host through:
# the address trinity-core reaches this Mac on (Ethernet, Wi-Fi, or Tart's private network with nat).
find_own_ip_address() {
    local host="$1" interface
    interface="$(route -n get "$host" 2>/dev/null | awk '/interface:/ { print $2 }')"
    own_ip_address=""
    [ -n "$interface" ] && own_ip_address="$(ifconfig "$interface" 2>/dev/null | awk '/inet / { print $2; exit }')"
    [ -n "$own_ip_address" ]
}

host_of_url() {
    local host="${1#*://}"
    host="${host%%/*}"
    printf '%s' "${host%%:*}"
}

# This Mac's name in Trinity: its local host name (Mac-Studio-2), as lowercase letters, numbers and dashes.
suggest_node_name() {
    local name
    name="$(scutil --get LocalHostName 2>/dev/null | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9\n-' '-' | cut -c 1-50)"
    case "$name" in
        [a-z]*) printf '%s' "$name" ;;
        *) printf 'mac-%s' "${name:-studio}" | cut -c 1-50 ;;
    esac
}

# Whether the backend accepts this id and token (the jump-keys address answers only the Mac's own token).
backend_accepts_node() {
    local backend_url="$1" node_id="$2" agent_token="$3"
    [ "$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 10 \
        --header "Authorization: Bearer $agent_token" \
        "$backend_url/api/instances/ssh-jump-keys?node_id=$node_id")" = "200" ]
}

backend_answers() {
    curl --fail --silent --output /dev/null --max-time 10 "$1/api/health"
}

# Adds this Mac to Trinity with the join code. Sets node_id, agent_token and node_name.
# Not through run: the join code and the token must not reach the log.
join_trinity() {
    local backend_url="$1" join_code="$2" reserved_cpu_cores=2 reserved_memory_in_gigabytes=8 reserved_disk_in_gigabytes=50
    node_name="$3"
    find_own_ip_address "$(host_of_url "$backend_url")" \
        || fail "Could not find this Mac's address on the network that reaches $(host_of_url "$backend_url")."
    success "This Mac's address: $own_ip_address (Trinity follows it by itself if it changes)"

    # trinity-core runs on this Mac, so its share is kept free for it, on top of what macOS needs.
    if core_virtual_machine_exists; then
        reserved_cpu_cores=$((2 + core_virtual_machine_cpu_cores))
        reserved_memory_in_gigabytes=$((8 + core_virtual_machine_memory_in_megabytes / 1024))
        reserved_disk_in_gigabytes=$((50 + core_virtual_machine_disk_in_gigabytes))
        note "Keeping $reserved_cpu_cores cores, $reserved_memory_in_gigabytes GB memory and $reserved_disk_in_gigabytes GB disk free for macOS and $core_virtual_machine_name."
    fi

    local response_file answer_status
    response_file="$(mktemp "${TMPDIR:-/tmp}/trinity-join.XXXXXX")"
    while :; do
        answer_status="$(curl --silent --output "$response_file" --write-out '%{http_code}' --max-time 20 \
            --header "Content-Type: application/json" \
            --data "{\"join_code\": \"$join_code\", \"name\": \"$node_name\",
                     \"agent_url\": \"http://$own_ip_address:$node_agent_port\", \"public_address\": \"$own_ip_address\",
                     \"reserved_cpu_cores\": $reserved_cpu_cores,
                     \"reserved_memory_in_gigabytes\": $reserved_memory_in_gigabytes,
                     \"reserved_disk_in_gigabytes\": $reserved_disk_in_gigabytes}" \
            "$backend_url/api/nodes/join")" || true
        log_line "  join answered ${answer_status:-nothing}"
        case "$answer_status" in
            201) break ;;
            409)
                warn "A Mac named $node_name is already in Trinity."
                node_name="$(ask "Another name for this Mac" "$node_name-2")"
                ;;
            401) rm -f "$response_file"; fail "The portal refused the join code.
Copy it again from Admin › Macs › Add Mac, then run the script again." ;;
            422) rm -f "$response_file"; fail "The portal refused these details: $(cat "$response_file" 2>/dev/null)" ;;
            *) rm -f "$response_file"; fail "Could not reach the portal at $backend_url (answer: ${answer_status:-none})." ;;
        esac
    done
    node_id="$(plutil -extract node.id raw -o - "$response_file")"
    agent_token="$(plutil -extract agent_token raw -o - "$response_file")"
    rm -f "$response_file"
    success "Joined Trinity as $node_name"
}

ask_portal_address() {
    local suggested_backend_url="$1" answer
    # Runs inside $(…): anything for the screen goes to stderr, only the address to stdout.
    note "The portal address and join code are in the portal: Admin › Macs › Add Mac." >&2
    while :; do
        answer="$(ask "Portal address, for example http://192.168.1.50" "$suggested_backend_url" TRINITY_PORTAL_ADDRESS)"
        answer="${answer%/}"
        case "$answer" in
            http://?* | https://?*) printf '%s' "$answer"; return ;;
        esac
        [ "$assume_yes" -eq 0 ] && [ -z "${TRINITY_PORTAL_ADDRESS:-}" ] \
            || fail "\"$answer\" is not a portal address: it starts with http:// or https://."
        note "It starts with http:// or https://, for example http://192.168.1.50" >&2
    done
}

join_or_keep_place() {
    local backend_url="$1" join_code="$2"
    step "Joining Trinity"
    local saved_backend_url=""
    node_id="" agent_token="" node_name=""
    if [ -f "$node_agent_folder/.env" ]; then
        saved_backend_url="$(sed -n 's/^BACKEND_URL=//p' "$node_agent_folder/.env")"
        node_id="$(sed -n 's/^NODE_ID=//p' "$node_agent_folder/.env")"
        agent_token="$(sed -n 's/^AGENT_TOKEN=//p' "$node_agent_folder/.env")"
    fi
    if [ -z "$backend_url" ]; then
        # Mac #1 saved trinity-core's newest address; other Macs suggest the address they used before.
        local suggested_backend_url="$saved_backend_url"
        [ -f "$core_address_file" ] && suggested_backend_url="$(cat "$core_address_file")"
        backend_url="$(ask_portal_address "$suggested_backend_url")"
    fi
    wait_until "Reaching the portal at $backend_url" 30 backend_answers "$backend_url" \
        || fail "The portal at $backend_url does not answer.
Check the address (Admin › Macs › Add Mac shows it) and that this Mac is on the same network."

    # Running the script again keeps the Mac it already is: to install a newer version, or after
    # trinity-core got a new address (the saved id and token still work at the new address).
    if [ -n "$node_id" ] && backend_accepts_node "$backend_url" "$node_id" "$agent_token"; then
        success "This Mac is already in Trinity (id $node_id); keeping it"
        [ "$backend_url" = "$saved_backend_url" ] || note "Its portal address changes from $saved_backend_url to $backend_url."
    else
        [ -n "$join_code" ] \
            || join_code="$(ask_private "Join code (press Enter if an admin added this Mac by hand)" "" TRINITY_JOIN_CODE)"
        join_code="$(printf '%s' "$join_code" | tr -d '[:space:]')"
        if [ -n "$join_code" ]; then
            [[ "$join_code" =~ ^[A-Za-z0-9_-]+$ ]] \
                || fail "That does not look like a join code. Copy it again from Admin › Macs › Add Mac."
            join_trinity "$backend_url" "$join_code" "$(suggest_node_name)"
        else
            node_id="$(ask "This Mac's id (Admin › Macs)")"
            agent_token="$(ask_secret "This Mac's agent token")"
            backend_accepts_node "$backend_url" "$node_id" "$agent_token" \
                || fail "The portal at $backend_url does not accept this id and token. Copy them again from Admin › Macs."
            success "The portal accepted this Mac's id and token"
        fi
    fi
    joined_backend_url="$backend_url"
}

# Sets instance_network_interface: the network instances' VMs join, bridged (en0), or empty for private.
# Asked once; running the script again (an update) keeps the answer saved in the node-agent's settings.
choose_instance_network() {
    step "Choosing how instances on this Mac are reached"
    if [ -f "$node_agent_folder/.env" ] && grep -q '^BRIDGED_NETWORK_INTERFACE=' "$node_agent_folder/.env"; then
        instance_network_interface="$(sed -n 's/^BRIDGED_NETWORK_INTERFACE=//p' "$node_agent_folder/.env")"
        success "Keeping the choice made before: ${instance_network_interface:-private}"
        return
    fi
    note "en0 (Ethernet, bridged): each instance gets its own address on the office network. People reach"
    note "  it directly (ssh admin@<address>, web apps at http://<address>:<port>). Needs the network to"
    note "  give addresses to the VMs. Its firewall lets in only ssh until the owner opens a port."
    note "private: instances are on a network inside this Mac, reachable only from this Mac."
    local suggested_network="private" answer
    if ! is_laptop && [ -n "$(ipconfig getifaddr en0 2>/dev/null || true)" ]; then
        suggested_network="en0"
    fi
    while :; do
        answer="$(ask "Network for instances: en0 or private" "$suggested_network" TRINITY_INSTANCE_NETWORK)"
        case "$answer" in
            private) instance_network_interface=""; return ;;
            en[0-9] | en[0-9][0-9]) instance_network_interface="$answer"; return ;;
        esac
        [ "$assume_yes" -eq 0 ] && [ -z "${TRINITY_INSTANCE_NETWORK:-}" ] \
            || fail "\"$answer\" is not a choice: use en0 (or another enN) or private."
        note "Type a network interface such as en0, or private."
    done
}

# Arguments, only when "core" continues here on Mac #1: the portal address and the join code.
set_up_node() {
    local backend_url="${1:-}" join_code="${2:-}"
    # "core" installed the tools already.
    [ -n "$backend_url" ] || install_tools

    join_or_keep_place "$backend_url" "$join_code"
    backend_url="$joined_backend_url"

    step "Getting the Ubuntu image for instances"
    note "Done now, so the first person who creates an instance does not wait for it."
    get_ubuntu_image

    instance_network_interface=""
    choose_instance_network
    install_node_agent "$backend_url" "$node_id" "$agent_token" "$instance_network_interface"
    set_up_language_models
    # "core" passes the portal address: this is Mac #1, which sends the copies.
    set_up_backup_copies "$backend_url" "$([ -n "${1:-}" ] && echo yes || echo no)"
    set_up_mac_accounts
    # Bridged instances have their own address, so ssh reaches them directly, without the jump account.
    if [ -n "$instance_network_interface" ]; then
        remove_jump_account
    else
        set_up_jump_account "$backend_url" "$node_id" "$agent_token"
    fi
    check_server_settings

    # "core" prints its own summary at the very end.
    [ -n "${1:-}" ] || print_node_summary "$backend_url"
}

print_node_summary() {
    local backend_url="$1"
    find_own_ip_address "$(host_of_url "$backend_url")" || own_ip_address="unknown"
    summary_start "This Mac is part of Trinity"
    summary_row "Portal" "$backend_url"
    summary_row "This Mac" "$own_ip_address (id $node_id)"
    if [ -n "$instance_network_interface" ]; then
        summary_row "Instances" "bridged to $instance_network_interface: each gets an office address"
    else
        summary_row "Instances" "private: reachable from this Mac only"
    fi
    summary_row "Language models" "exo $exo_version installed; switch on for this Mac in Admin › Macs"
    summary_row "People's accounts" "made by the node-agent for everyone with mac_accounts.use"
    summary_row "Node-agent log" "$(short_path "$log_folder/node-agent.log")"
    summary_end
    say "Next"
    note "Within a minute this Mac shows as online in the portal under Admin › Macs."
    note "Keep $(id -un) logged in: the node-agent and the VMs run in this user's session."
}

# The portal (trinity-core) calls the node-agent on port 7070. With the macOS firewall on, macOS asks
# once whether python may accept connections; a "Deny" (or nobody there to answer) blocks every call,
# while the Mac still looks online because its own reports go out. So the script allows it up front.
allow_node_agent_through_firewall() {
    local firewall="/usr/libexec/ApplicationFirewall/socketfilterfw" python_program
    if ! "$firewall" --getglobalstate | grep "enabled" >/dev/null; then
        success "The macOS firewall is off; nothing to let through"
        return
    fi
    # The real program behind the venv's python link: the firewall decides per program file.
    python_program="$("$node_agent_folder/.venv/bin/python" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
    run "Letting the node-agent through the macOS firewall" unblock_in_firewall "$firewall" "$python_program"
    if "$firewall" --getblockall | grep "enabled" >/dev/null; then
        warn "The firewall blocks all incoming connections, so the portal cannot reach this Mac.
Turn off \"Block all incoming connections\" in System Settings › Network › Firewall › Options."
    fi
}

unblock_in_firewall() {
    sudo "$1" --add "$2"
    sudo "$1" --unblockapp "$2"
}

copy_node_agent() {
    mkdir -p "$node_agent_folder"
    rsync -a --delete --exclude .venv --exclude .env --exclude __pycache__ \
        "$trinity_folder/node-agent/" "$node_agent_folder/"
    (cd "$node_agent_folder" && uv sync --frozen --no-dev)
}

node_agent_answers() {
    curl --fail --silent --output /dev/null --header "Authorization: Bearer $1" "http://localhost:$node_agent_port/status"
}

install_node_agent() {
    local backend_url="$1" node_id="$2" agent_token="$3" instance_network_interface="$4"

    step "Installing the node-agent"
    run "Copying the node-agent to $(short_path "$node_agent_folder") and installing its Python packages" copy_node_agent
    (
        umask 077
        cat >"$node_agent_folder/.env" <<EOF
BACKEND_URL=$backend_url
NODE_ID=$node_id
AGENT_TOKEN=$agent_token
# Empty: instances on a network inside this Mac (private). en0: bridged, each with its own address.
# Applies to instances started from now on; running ones keep their network until they are restarted.
BRIDGED_NETWORK_INTERFACE=$instance_network_interface
EOF
    )
    success "Settings saved (only $(id -un) can read them)"

    allow_node_agent_through_firewall
    install_launch_agent "com.trinity.node-agent" "$node_agent_folder" "$log_folder/node-agent.log" restart \
        "$node_agent_folder/.venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port "$node_agent_port" --no-access-log

    wait_until "Waiting for the node-agent to answer on port $node_agent_port" 60 node_agent_answers "$agent_token" \
        || warn "The node-agent does not answer yet. See $(short_path "$log_folder/node-agent.log")"
}

create_jump_account() {
    sudo sysadminctl -addUser "$jump_username" -fullName "Trinity jump" \
        -shell /usr/bin/false -password "$(openssl rand -hex 32)"
    sudo dscl . -create "/Users/$jump_username" IsHidden 1
}

# Uses backend_url, node_id and agent_token of set_up_jump_account (not arguments: run logs its arguments).
write_jump_files() {
    # When Remote Login is limited to some users, this group lists them.
    if dscl . -read /Groups/com.apple.access_ssh >/dev/null 2>&1; then
        sudo dseditgroup -o edit -a "$jump_username" -t user com.apple.access_ssh
    fi

    # Read by the keys command, which sshd runs as the jump user.
    sudo mkdir -p "$(dirname "$jump_keys_settings")"
    printf 'BACKEND_URL=%s\nNODE_ID=%s\nAGENT_TOKEN=%s\n' "$backend_url" "$node_id" "$agent_token" \
        | sudo tee "$jump_keys_settings" >/dev/null
    sudo chown "$jump_username:wheel" "$jump_keys_settings"
    sudo chmod 400 "$jump_keys_settings"

    # sshd only runs a keys command that root owns and nobody else can change.
    sudo mkdir -p "$(dirname "$jump_keys_command")"
    sudo tee "$jump_keys_command" >/dev/null <<EOF
#!/bin/bash
# Run by sshd when someone connects as $jump_username: prints the keys the portal allows on this Mac.
[ "\${1:-}" = "$jump_username" ] || exit 0
read_setting() { /usr/bin/sed -n "s/^\$1=//p" "$jump_keys_settings"; }
exec /usr/bin/curl --fail --silent --show-error --max-time 5 \\
    --header "Authorization: Bearer \$(read_setting AGENT_TOKEN)" \\
    "\$(read_setting BACKEND_URL)/api/instances/ssh-jump-keys?node_id=\$(read_setting NODE_ID)"
EOF
    sudo chown root:wheel "$jump_keys_command"
    sudo chmod 755 "$jump_keys_command"

    sudo tee "$jump_sshd_settings" >/dev/null <<EOF
# Trinity: $jump_username may only forward connections, to the addresses its keys allow (see $jump_keys_command).
Match User $jump_username
    AuthorizedKeysFile none
    AuthorizedKeysCommand $jump_keys_command %u
    AuthorizedKeysCommandUser $jump_username
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    PermitTTY no
    X11Forwarding no
    AllowAgentForwarding no
    AllowTcpForwarding local
    ForceCommand /usr/bin/false
EOF
    sudo chmod 644 "$jump_sshd_settings"
}

remove_jump_sshd_settings() {
    sudo rm -f "$jump_sshd_settings"
}

# The rules must be valid, and apply to the jump account only, never to anyone else who uses ssh on this Mac.
jump_rules_apply_only_to_jump_account() {
    sudo sshd -t || { echo "sshd rejected the settings."; return 1; }
    local jump_rules other_user_rules
    jump_rules="$(sudo sshd -T -C "user=$jump_username,host=check,addr=127.0.0.1")"
    other_user_rules="$(sudo sshd -T -C "user=$(id -un),host=check,addr=127.0.0.1")"
    grep -qi '^forcecommand /usr/bin/false' <<<"$jump_rules" \
        || { echo "The rules do not apply to $jump_username."; return 1; }
    if grep -qi '^forcecommand /usr/bin/false' <<<"$other_user_rules"; then
        echo "The rules also apply to $(id -un)."
        return 1
    fi
}

set_up_jump_account() {
    local backend_url="$1" node_id="$2" agent_token="$3"

    step "Setting up the $jump_username account that ssh passes through"
    note "It cannot log in or run anything: it only forwards each person to port 22 of their own running VMs."
    note "Its keys come live from the portal, so new keys work at once and disabled people are locked out."

    if id "$jump_username" >/dev/null 2>&1; then
        success "The $jump_username account exists"
    else
        run "Creating the hidden $jump_username account" create_jump_account
    fi
    grep -q "^Include /etc/ssh/sshd_config.d/\*" /etc/ssh/sshd_config \
        || warn "/etc/ssh/sshd_config does not include sshd_config.d; add: Include /etc/ssh/sshd_config.d/*"
    run "Writing its ssh rules and keys command" write_jump_files
    on_failure=remove_jump_sshd_settings \
        failure_message="The $jump_username ssh rules did not check out, so they were removed again." \
        run "Checking the ssh rules apply to $jump_username only" jump_rules_apply_only_to_jump_account

    if sudo systemsetup -getremotelogin 2>/dev/null | grep "On" >/dev/null; then
        success "Remote Login is on"
    else
        failure_message="Turn on Remote Login by hand: System Settings › General › Sharing › Remote Login." \
            try "Turning on Remote Login" sudo systemsetup -setremotelogin on
    fi
}

delete_jump_account() {
    if dscl . -read /Groups/com.apple.access_ssh >/dev/null 2>&1; then
        sudo dseditgroup -o edit -d "$jump_username" -t user com.apple.access_ssh 2>/dev/null || true
    fi
    sudo sysadminctl -deleteUser "$jump_username" || true
    ! id "$jump_username" >/dev/null 2>&1
}

remove_jump_files() {
    sudo rm -f "$jump_sshd_settings" "$jump_keys_command" "$jump_keys_settings"
    sudo rmdir "$(dirname "$jump_keys_settings")" 2>/dev/null || true
}

# On a Mac with bridged instances: removes the jump account and its ssh settings if an earlier run set
# them up (when this Mac's instances were still private), so no unused account stays on the Mac.
remove_jump_account() {
    step "Checking for the $jump_username account (not needed: instances have their own address)"
    if ! id "$jump_username" >/dev/null 2>&1 && [ ! -e "$jump_sshd_settings" ] \
            && [ ! -e "$jump_keys_command" ] && [ ! -e "$jump_keys_settings" ]; then
        success "There is no $jump_username account on this Mac"
        return
    fi
    note "It was left from an earlier setup, when instances on this Mac were private."
    # The account goes first, so it never exists without the ssh rules that limit it.
    if id "$jump_username" >/dev/null 2>&1; then
        failure_message="Its ssh rules stay in place, so the account stays limited. Remove it by hand:
sudo sysadminctl -deleteUser $jump_username" \
            try "Removing the $jump_username account" delete_jump_account
        [ "$try_succeeded" -eq 1 ] || return 0
    fi
    run "Removing its ssh rules and keys command" remove_jump_files
}

# ── node: people's own accounts on the Mac (ssh to macOS itself) ────────────

# Everyone with mac_accounts.use in the portal gets their own macOS account on every Mac: a standard user
# (no admin rights, no sudo), hidden from the login window, logging in over ssh with the SSH keys they added
# in the portal. The node-agent creates, locks and deletes the accounts itself, as the portal says; setup
# does what needs root, once: the helper it does that with, the sudo rule, the group, and sshd's rule.
set_up_mac_accounts() {
    step "People's own accounts on this Mac (ssh to macOS, from the portal)"
    note "The node-agent creates them for everyone with mac_accounts.use; their portal SSH keys log them in."
    run "Keeping $(id -un)'s home folder private (Trinity's settings and tokens are in it)" keep_home_folder_private
    if dscl . -read "/Groups/$mac_accounts_group" >/dev/null 2>&1; then
        success "The $mac_accounts_group group exists"
    else
        run "Creating the $mac_accounts_group group" \
            sudo dseditgroup -o create -r "Trinity: people's own accounts" "$mac_accounts_group"
    fi
    run "Installing the program the node-agent creates and locks accounts with" install_mac_accounts_helper
    run "Letting the node-agent run that program (and nothing else) as root" install_mac_accounts_sudo_rule
    run "Writing the ssh rule: these accounts log in with their portal SSH keys only" write_mac_accounts_ssh_files
    on_failure=remove_mac_accounts_sshd_settings \
        failure_message="The ssh rule for people's accounts did not check out, so it was removed again." \
        run "Checking the ssh rule leaves $(id -un) as it was" mac_accounts_rules_leave_own_user_alone
    run "Checking the node-agent may run it without a password" mac_accounts_helper_works
    if ! exo_firewall_keeps_accounts_away; then
        warn "This Mac's firewall does not keep people's accounts away from exo (it has no login there).
Until it does, give mac_accounts.use only to people you would trust with exo itself."
    fi
    if sudo systemsetup -getremotelogin 2>/dev/null | grep "On" >/dev/null; then
        success "Remote Login is on"
    else
        failure_message="Turn on Remote Login by hand: System Settings › General › Sharing › Remote Login." \
            try "Turning on Remote Login" sudo systemsetup -setremotelogin on
    fi
}

# The sudo rule is in place (the node-agent has no password to give), and the helper answers.
mac_accounts_helper_works() {
    sudo -l -U "$(id -un)" | grep -F "NOPASSWD: $mac_accounts_helper" >/dev/null \
        || { echo "sudo does not let $(id -un) run $mac_accounts_helper without a password."; return 1; }
    sudo "$mac_accounts_helper" list >/dev/null
}

# The other accounts on this Mac must not read Trinity's settings (the agent token is in ~/.trinity).
keep_home_folder_private() {
    chmod 700 "$HOME"
    chmod 700 "$trinity_home"
}

install_mac_accounts_helper() {
    local helper_file
    helper_file="$(mktemp "${TMPDIR:-/tmp}/trinity-mac-accounts.XXXXXX")"
    write_mac_accounts_helper >"$helper_file"
    bash -n "$helper_file"
    sudo mkdir -p "$(dirname "$mac_accounts_helper")"
    sudo install -m 755 -o root -g wheel "$helper_file" "$mac_accounts_helper"
    rm -f "$helper_file"
    # When Remote Login is limited to some users, the group is let in as a whole.
    if dscl . -read /Groups/com.apple.access_ssh >/dev/null 2>&1; then
        sudo dseditgroup -o edit -a "$mac_accounts_group" -t group com.apple.access_ssh
    fi
}

install_mac_accounts_sudo_rule() {
    local rule_file
    rule_file="$(mktemp "${TMPDIR:-/tmp}/trinity-sudo-rule.XXXXXX")"
    printf '# Trinity (setup-mac.sh): the node-agent creates, locks and deletes people'"'"'s accounts with this one program.\n%s ALL=(root) NOPASSWD: %s\n' \
        "$(id -un)" "$mac_accounts_helper" >"$rule_file"
    sudo visudo -c -q -f "$rule_file"
    sudo install -m 440 -o root -g wheel "$rule_file" "$mac_accounts_sudo_rule"
    rm -f "$rule_file"
}

# The helper, run as root by the node-agent (sudo). Every argument is checked: it only ever touches
# accounts in the group with a user id in the range, so the Mac's own users stay out of its reach.
write_mac_accounts_helper() {
    cat <<EOF
#!/bin/bash
# Trinity (setup-mac.sh): creates, locks, unlocks and deletes people's own accounts on this Mac.
# The node-agent runs it with sudo, as the portal says. It only touches accounts in the $mac_accounts_group
# group with user ids $mac_accounts_first_user_id-$mac_accounts_last_user_id: the Mac's own users are out of its reach.
#
#   list                        one line per account: username user_id active|locked
#   create <username> <name>    a standard user, hidden, home folder only they can open (unlocks one that exists)
#   unlock <username>
#   lock <username>             no logins, and every program it runs is stopped
#   delete <username>           the account and its home folder
#   disk-usage <username>       the home folder's size in megabytes
set -euo pipefail
PATH=/usr/bin:/bin:/usr/sbin:/sbin
group="$mac_accounts_group"
first_user_id=$mac_accounts_first_user_id
last_user_id=$mac_accounts_last_user_id
EOF
    cat <<'EOF'
shell=/bin/zsh
locked_shell=/usr/bin/false

fail() { echo "$*" >&2; exit 1; }

check_username() {
    [[ "${1:-}" =~ ^[a-z][a-z0-9._-]{0,30}$ ]] || fail "Not a Trinity username: ${1:-}"
}

user_id_of() {
    dscl . -read "/Users/$1" UniqueID 2>/dev/null | awk '{ print $2 }'
}

is_trinity_account() {
    local user_id
    user_id="$(user_id_of "$1")"
    [[ "$user_id" =~ ^[0-9]+$ ]] && [ "$user_id" -ge "$first_user_id" ] && [ "$user_id" -le "$last_user_id" ] \
        && dseditgroup -o checkmember -m "$1" "$group" >/dev/null 2>&1
}

check_trinity_account() {
    check_username "$1"
    is_trinity_account "$1" || fail "$1 is not one of Trinity's accounts on this Mac; it is left alone."
}

group_members() {
    dscl . -read "/Groups/$group" GroupMembership 2>/dev/null | sed 's/^GroupMembership://' | tr ' ' '\n' | sed '/^$/d'
}

free_user_id() {
    local used_user_ids user_id
    used_user_ids="$(dscl . -list /Users UniqueID | awk '{ print $2 }')"
    for ((user_id = first_user_id; user_id <= last_user_id; user_id++)); do
        grep -qx "$user_id" <<<"$used_user_ids" || { echo "$user_id"; return; }
    done
    fail "No free user id left between $first_user_id and $last_user_id."
}

stop_programs() {
    local user_id
    user_id="$(user_id_of "$1")"
    launchctl bootout "user/$user_id" >/dev/null 2>&1 || true
    pkill -KILL -U "$user_id" >/dev/null 2>&1 || true
}

list_accounts() {
    local username state
    for username in $(group_members); do
        is_trinity_account "$username" || continue
        state=active
        [ "$(dscl . -read "/Users/$username" UserShell 2>/dev/null | awk '{ print $2 }')" = "$locked_shell" ] && state=locked
        echo "$username $(user_id_of "$username") $state"
    done
}

create_account() {
    check_username "$1"
    local full_name="${2:-$1}" user_id
    full_name="$(printf '%s' "$full_name" | tr -d '\n\r:' | cut -c 1-100)"
    if id "$1" >/dev/null 2>&1; then
        is_trinity_account "$1" || fail "An account named $1 already exists on this Mac and is not Trinity's; it is left alone."
        unlock_account "$1"
        return
    fi
    user_id="$(free_user_id)"
    # A long random password nobody knows: ssh lets these accounts in with keys only.
    sysadminctl -addUser "$1" -fullName "$full_name" -UID "$user_id" -shell "$shell" -home "/Users/$1" \
        -password "$(openssl rand -hex 32)" >/dev/null 2>&1 || true
    [ "$(user_id_of "$1")" = "$user_id" ] || fail "macOS did not create the account $1."
    dscl . -create "/Users/$1" IsHidden 1
    dseditgroup -o edit -a "$1" -t user "$group"
    [ -d "/Users/$1" ] || createhomedir -c -u "$1" >/dev/null 2>&1 || true
    [ -d "/Users/$1" ] || fail "macOS did not make the home folder of $1."
    chown "$1" "/Users/$1"
    chmod 700 "/Users/$1"
}

unlock_account() {
    check_trinity_account "$1"
    dscl . -create "/Users/$1" UserShell "$shell"
    pwpolicy -u "$1" -enableuser >/dev/null 2>&1 || true
}

lock_account() {
    check_trinity_account "$1"
    dscl . -create "/Users/$1" UserShell "$locked_shell"
    pwpolicy -u "$1" -disableuser >/dev/null 2>&1 || true
    stop_programs "$1"
}

delete_account() {
    check_trinity_account "$1"
    lock_account "$1"
    sysadminctl -deleteUser "$1" >/dev/null 2>&1 || true
    if id "$1" >/dev/null 2>&1; then
        fail "macOS did not delete the account $1."
    fi
    # sysadminctl deletes the home folder too; this is in case it did not. The name was checked above.
    if [ -d "/Users/$1" ]; then
        rm -rf "/Users/$1"
    fi
}

disk_usage() {
    check_trinity_account "$1"
    du -sk "/Users/$1" 2>/dev/null | awk '{ print int($1 / 1024) }'
}

case "${1:-}" in
    list) list_accounts ;;
    create) create_account "${2:-}" "${3:-}" ;;
    unlock) unlock_account "${2:-}" ;;
    lock) lock_account "${2:-}" ;;
    delete) delete_account "${2:-}" ;;
    disk-usage) disk_usage "${2:-}" ;;
    *) fail "Say list, create, unlock, lock, delete or disk-usage." ;;
esac
EOF
}

write_mac_accounts_ssh_files() {
    # sshd runs the keys command as this user, who can read the node-agent's settings (the agent token).
    # The token goes to curl on its standard input, never as an argument: every user on the Mac sees arguments.
    local keys_file
    keys_file="$(mktemp "${TMPDIR:-/tmp}/trinity-keys-command.XXXXXX")"
    cat >"$keys_file" <<EOF
#!/bin/bash
# Trinity (setup-mac.sh): run by sshd when someone logs in to one of the people's accounts on this Mac.
# Prints the SSH keys the portal allows for that account now: the person's portal keys, or nothing.
username="\${1:-}"
[[ "\$username" =~ ^[a-z][a-z0-9._-]{0,30}\$ ]] || exit 0
settings="$node_agent_folder/.env"
read_setting() { /usr/bin/sed -n "s/^\$1=//p" "\$settings"; }
printf 'Authorization: Bearer %s\\n' "\$(read_setting AGENT_TOKEN)" \\
    | exec /usr/bin/curl --fail --silent --show-error --max-time 5 --get --header @- \\
        --data-urlencode "node_id=\$(read_setting NODE_ID)" --data-urlencode "username=\$username" \\
        "\$(read_setting BACKEND_URL)/api/mac-accounts/authorized-keys"
EOF
    bash -n "$keys_file"
    sudo mkdir -p "$(dirname "$mac_accounts_keys_command")"
    # sshd only runs a keys command that root owns and nobody else can change.
    sudo install -m 755 -o root -g wheel "$keys_file" "$mac_accounts_keys_command"
    rm -f "$keys_file"

    sudo tee "$mac_accounts_sshd_settings" >/dev/null <<EOF
# Trinity: people's own accounts log in with the SSH keys they added in the portal, asked for at each login
# (see $mac_accounts_keys_command). No passwords, and no keys of their own in ~/.ssh.
Match Group $mac_accounts_group
    AuthorizedKeysFile none
    AuthorizedKeysCommand $mac_accounts_keys_command %u
    AuthorizedKeysCommandUser $(id -un)
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AuthenticationMethods publickey
EOF
    sudo chmod 644 "$mac_accounts_sshd_settings"
}

remove_mac_accounts_sshd_settings() {
    sudo rm -f "$mac_accounts_sshd_settings"
}

# The rule must be valid, and must not change how this Mac's own user logs in.
mac_accounts_rules_leave_own_user_alone() {
    sudo sshd -t || { echo "sshd rejected the settings."; return 1; }
    if sudo sshd -T -C "user=$(id -un),host=check,addr=127.0.0.1" | grep -i "^authorizedkeyscommand $mac_accounts_keys_command" >/dev/null; then
        echo "The rule also applies to $(id -un)."
        return 1
    fi
}

# ── node: language models (exo) ─────────────────────────────────────────────

# exo is installed on every Mac, but runs only on the Macs where language models are switched on in the
# portal (Admin › Macs): the node-agent learns that from the backend and starts or stops exo itself.
# Setup does what needs admin rights, once: the firewall rule and the GPU memory limit.
set_up_language_models() {
    step "Language models (exo $exo_version, switched on per Mac in the portal)"
    install_exo
    run "Writing the firewall rule that keeps exo's port $exo_api_port off the office network" install_exo_firewall
    wait_until "Checking the firewall rule is on" 30 exo_firewall_is_on \
        || fail "The firewall rule for exo did not turn on (exo's API has no login, so it must be on).
See: sudo pfctl -a $exo_firewall_anchor -s rules"
    set_gpu_memory_limit
    write_exo_launch_files
}

exo_program() {
    printf '%s' "$exo_folder/$exo_version/exo"
}

# Downloads the pinned DMG (unless a checked copy is there), checks its SHA-256, and copies out only the
# command-line exo inside it: no app, no menu-bar icon, no automatic updates, no network changes.
install_exo() {
    if [ -x "$(exo_program)" ]; then
        success "exo $exo_version is installed"
        return
    fi
    local download_folder="$trinity_home/downloads"
    local download_file="$download_folder/EXO-$exo_version.dmg"
    mkdir -p "$download_folder"
    if [ ! -f "$download_file" ] || [ "$(file_sha256 "$download_file")" != "$exo_download_sha256" ]; then
        rm -f "$download_file"
        failure_message="Could not download exo. Check this Mac reaches github.com, then run the script again." \
            run_in_view "Downloading exo $exo_version (about 400 MB)" \
            curl --fail --location --progress-bar --output "$download_file" "$exo_download_url"
    fi
    if [ "$(file_sha256 "$download_file")" != "$exo_download_sha256" ]; then
        rm -f "$download_file"
        fail "The exo download is not the file Trinity was tested with (its SHA-256 differs), so it was deleted.
Run the script again; if it happens again, do not use this network for the download."
    fi
    success "The download is exactly exo $exo_version (SHA-256 checked)"
    on_failure=detach_exo_download run "Copying the exo program out of the download" copy_exo_out_of_download "$download_file"
    rm -f "$download_file"
    remove_other_exo_versions
}

file_sha256() {
    shasum -a 256 "$1" | cut -d ' ' -f 1
}

exo_mount_folder="${TMPDIR:-/tmp}/trinity-exo-download"

copy_exo_out_of_download() {
    local download_file="$1" new_folder="$exo_folder/$exo_version.partial"
    mkdir -p "$exo_mount_folder" "$exo_folder"
    hdiutil attach -nobrowse -readonly -noautoopen -mountpoint "$exo_mount_folder" "$download_file" >/dev/null
    rm -rf "$new_folder"
    ditto "$exo_mount_folder/EXO.app/Contents/Resources/exo" "$new_folder"
    hdiutil detach "$exo_mount_folder" >/dev/null
    # Signed by Exo Technologies Ltd and notarized by Apple; refuses a program that was changed.
    codesign --verify --strict "$new_folder/exo"
    rm -rf "${new_folder%.partial}"
    mv "$new_folder" "${new_folder%.partial}"
}

detach_exo_download() {
    hdiutil detach "$exo_mount_folder" >/dev/null 2>&1 || true
}

# After an update, older exo versions are no longer used. Only folders named like a version
# (1.0.71): the node-agent keeps the Hugging Face token in a folder next to them.
remove_other_exo_versions() {
    local version_folder version
    for version_folder in "$exo_folder"/*/; do
        version="$(basename "$version_folder")"
        [[ "$version" =~ ^[0-9]+(\.[0-9]+)+$ ]] || continue
        [ "$version" = "$exo_version" ] || rm -rf "$version_folder"
    done
}

# The Thunderbolt network interfaces (Thunderbolt Bridge and each Thunderbolt port), one per line.
thunderbolt_interfaces() {
    networksetup -listallhardwareports | awk '
        /^Hardware Port: Thunderbolt/ { thunderbolt = 1; next }
        /^Hardware Port:/ { thunderbolt = 0 }
        thunderbolt && /^Device:/ { print $2 }'
}

# exo's API has no login and listens on every network. The Macs' exo also check each other through it
# (that is how exo learns which Macs are cabled together), so it stays open on Thunderbolt and on this
# Mac itself, and is closed everywhere else. The rules sit in their own anchor under com.apple/, which
# macOS's own firewall configuration already includes; a boot-time LaunchDaemon loads them and turns pf on.
install_exo_firewall() {
    local interfaces rules_file daemon_plist
    interfaces="$(thunderbolt_interfaces | tr '\n' ' ')"
    rules_file="$(mktemp "${TMPDIR:-/tmp}/trinity-exo-firewall.XXXXXX")"
    write_exo_firewall_rules "$interfaces" yes >"$rules_file"
    if ! sudo pfctl -q -n -a "$exo_firewall_anchor" -f "$rules_file" 2>/dev/null; then
        # Without the line that keeps people's own accounts away from exo, if this macOS refuses it.
        echo "This macOS's firewall refused the rule for people's own accounts; they could reach exo directly."
        write_exo_firewall_rules "$interfaces" no >"$rules_file"
        sudo pfctl -q -n -a "$exo_firewall_anchor" -f "$rules_file"
    fi
    sudo install -m 644 -o root -g wheel "$rules_file" "$exo_firewall_rules"
    rm -f "$rules_file"

    daemon_plist="$(launch_daemon_plist "$exo_firewall_daemon" /bin/sh -c \
        "/sbin/pfctl -s rules 2>/dev/null | /usr/bin/grep -F 'anchor \"com.apple/*\"' >/dev/null || /sbin/pfctl -q -f /etc/pf.conf; /sbin/pfctl -q -a $exo_firewall_anchor -f $exo_firewall_rules && /sbin/pfctl -q -E")"
    install_launch_daemon "$exo_firewall_daemon" "$daemon_plist"
}

# Arguments: the Thunderbolt interfaces, and whether to keep people's own accounts away from exo (yes or no).
write_exo_firewall_rules() {
    local interfaces="$1" with_accounts_rule="$2"
    printf '# Trinity (setup-mac.sh): exo'"'"'s API has no login. Open only on this Mac and over Thunderbolt.\n'
    if [ "$with_accounts_rule" = "yes" ]; then
        # Outgoing, from the programs of people's own accounts (user ids $mac_accounts_first_user_id-$mac_accounts_last_user_id):
        # never to exo, here or on the other Macs, so the portal's logins and records cannot be gone around.
        printf '# People'"'"'s own accounts on this Mac never reach exo, here or on the other Macs.\n'
        # 52413 and 52414 too: exo 1.0.71's own discovery and cluster ports.
        printf 'block return out quick proto { tcp udp } to any port { 52413 52414 %s %s } user %s >< %s\n' \
            "$exo_api_port" "$exo_cluster_port" "$((mac_accounts_first_user_id - 1))" "$((mac_accounts_last_user_id + 1))"
    fi
    printf 'pass in quick on lo0 proto tcp to any port %s\n' "$exo_api_port"
    [ -z "${interfaces// /}" ] || printf 'pass in quick on { %s} proto tcp to any port %s\n' "$interfaces" "$exo_api_port"
    printf 'block drop in quick proto tcp to any port %s\n' "$exo_api_port"
}

exo_firewall_keeps_accounts_away() {
    sudo pfctl -a "$exo_firewall_anchor" -s rules 2>/dev/null | grep "block return out quick" >/dev/null
}

exo_firewall_is_on() {
    sudo pfctl -s info 2>/dev/null | grep "Status: Enabled" >/dev/null \
        && sudo pfctl -a "$exo_firewall_anchor" -s rules 2>/dev/null | grep "block drop in quick" >/dev/null
}

# A LaunchDaemon (runs as root at every start of the Mac) that runs the given program once.
launch_daemon_plist() {
    local label="$1" argument program_arguments=""
    shift
    for argument in "$@"; do
        argument="${argument//&/&amp;}"
        argument="${argument//</&lt;}"
        program_arguments+="        <string>${argument//>/&gt;}</string>"$'\n'
    done
    cat <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$label</string>
    <key>ProgramArguments</key>
    <array>
$program_arguments    </array>
    <key>RunAtLoad</key>
    <true/>
</dict>
</plist>
EOF
}

# Writes the LaunchDaemon and runs it now (loading it runs it, as at every start of the Mac).
install_launch_daemon() {
    local label="$1" plist_contents="$2" plist_file="/Library/LaunchDaemons/$1.plist" new_file
    new_file="$(mktemp "${TMPDIR:-/tmp}/trinity-daemon.XXXXXX")"
    printf '%s\n' "$plist_contents" >"$new_file"
    plutil -lint "$new_file" >/dev/null
    sudo launchctl bootout "system/$label" 2>/dev/null || true
    sudo install -m 644 -o root -g wheel "$new_file" "$plist_file"
    rm -f "$new_file"
    sudo launchctl bootstrap system "$plist_file"
}

# macOS lets the GPU take about three quarters of the memory. Models may take all but 8 GB: Trinity's own
# bookkeeping keeps models and instances from overfilling the Mac. Set again at every start of the Mac.
set_gpu_memory_limit() {
    if ! sysctl -n iogpu.wired_limit_mb >/dev/null 2>&1; then
        warn "This macOS has no GPU memory limit setting (iogpu.wired_limit_mb); models keep macOS's default."
        return
    fi
    local total_memory_in_megabytes limit_in_megabytes
    total_memory_in_megabytes=$(($(sysctl -n hw.memsize) / 1024 / 1024))
    limit_in_megabytes=$((total_memory_in_megabytes - memory_kept_for_macos_in_megabytes))
    run "Letting models use $((limit_in_megabytes / 1024)) GB of this Mac's $((total_memory_in_megabytes / 1024)) GB" \
        install_launch_daemon "$gpu_memory_daemon" \
        "$(launch_daemon_plist "$gpu_memory_daemon" /usr/sbin/sysctl "iogpu.wired_limit_mb=$limit_in_megabytes")"
}

# The start script and launchd file for exo. Not in ~/Library/LaunchAgents, so macOS does not start exo
# by itself at login: the node-agent loads it (launchctl bootstrap) when language models are switched on
# for this Mac, and unloads it when they are switched off. The node-agent also writes exo's settings
# (the cluster key) and the Hugging Face token, which it gets from the backend with the agent token.
write_exo_launch_files() {
    local start_script="$exo_folder/start-exo.sh" plist_file="$exo_folder/$exo_launch_label.plist"
    local files_before files_after
    files_before="$(cat "$start_script" "$plist_file" 2>/dev/null || true)"
    cat >"$start_script" <<EOF
#!/bin/bash
# Starts exo $exo_version with Trinity's settings. Written by setup-mac.sh; loaded by the node-agent
# when language models are switched on for this Mac in the portal.
set -euo pipefail
settings_file="$exo_settings_file"
if [ ! -f "\$settings_file" ]; then
    echo "\$settings_file is missing: the node-agent writes it when language models are switched on." >&2
    exit 1
fi
set -a
source "\$settings_file"
set +a
exec "$(exo_program)" --api-port $exo_api_port --libp2p-port $exo_cluster_port
EOF
    chmod 755 "$start_script"
    launch_agent_plist "$exo_launch_label" "$exo_folder" "$log_folder/exo.log" /bin/bash "$start_script" >"$plist_file"
    plutil -lint "$plist_file" >/dev/null
    files_after="$(cat "$start_script" "$plist_file")"
    allow_exo_through_firewall

    if [ "$files_before" != "$files_after" ] && launch_agent_is_loaded "$exo_launch_label"; then
        # Restarting unloads every model it runs; only for a new exo version or changed settings.
        launchctl bootout "gui/$(id -u)/$exo_launch_label" 2>/dev/null || true
        success "exo stopped to take the new version; the node-agent starts it again within a minute"
    elif launch_agent_is_loaded "$exo_launch_label"; then
        success "exo runs (language models are switched on for this Mac)"
    else
        success "exo is ready. It runs once language models are switched on for this Mac in Admin › Macs"
    fi
}

# Like the node-agent: with the macOS firewall on, exo would wait for someone to click "Allow" before the
# other Macs could reach it over Thunderbolt. Its port stays closed to the office network by the pf rule.
allow_exo_through_firewall() {
    local firewall="/usr/libexec/ApplicationFirewall/socketfilterfw"
    "$firewall" --getglobalstate | grep "enabled" >/dev/null || return 0
    run "Letting exo through the macOS firewall (to the other Macs over Thunderbolt)" \
        unblock_in_firewall "$firewall" "$exo_folder/$exo_version/exo"
}

# ── Start ────────────────────────────────────────────────────────────────────

# core or node, wherever it stands among the options (start_script checks the arguments properly).
what_to_set_up=""
for argument in "$@"; do
    case "$argument" in
        core) what_to_set_up=core total_steps=18 ;;
        node) what_to_set_up=node total_steps=10 ;;
    esac
done
case "$what_to_set_up" in
    core) title="Mac #1: trinity-core and node" description="Creates trinity-core with the portal, backend and database, and makes this Mac a node." ;;
    *) title="Node" description="Joins this Mac to Trinity, so it runs instances." ;;
esac
start_script "setup-mac-${what_to_set_up:-node}" "$title" "$description" "$@"

check_this_mac "$what_to_set_up"
case "$what_to_set_up" in
    core) set_up_core ;;
    node) set_up_node ;;
esac
finish
