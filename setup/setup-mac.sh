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
#
# Order: setup-mac-server.sh on every Mac first, then core on Mac #1, then node on Mac #2 and #3. Both are safe to run again, for example to install
# a newer version of Trinity: a Mac that already joined keeps its place.

set -euo pipefail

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

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

# Numbered steps: set total_steps before the first one.
step_number=0
total_steps=0
step() {
    step_number=$((step_number + 1))
    printf '\n\033[1m==> Step %d of %d: %s\033[0m\n' "$step_number" "$total_steps" "$*"
}

# wait_until "what" seconds command…  Runs the command every 2 seconds until it succeeds, showing the time so far.
# Returns 1 when it has not succeeded within the given seconds.
wait_until() {
    local description="$1" timeout_in_seconds="$2" started_at=$SECONDS elapsed
    shift 2
    while ! "$@" >/dev/null 2>&1; do
        elapsed=$((SECONDS - started_at))
        if [ "$elapsed" -ge "$timeout_in_seconds" ]; then
            printf '\n'
            return 1
        fi
        printf '\r    %s… %d:%02d ' "$description" $((elapsed / 60)) $((elapsed % 60))
        sleep 2
    done
    elapsed=$((SECONDS - started_at))
    printf '\r    %s… done after %d:%02d\n' "$description" $((elapsed / 60)) $((elapsed % 60))
}
note() { printf '    %s\n' "$*"; }
warn() { printf '\n\033[33mWarning: %s\033[0m\n' "$*"; }
fail() { printf '\n\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

# ask "Question" "default" → the answer, or the default when the answer is empty.
ask() {
    local question="$1" default="${2:-}" answer
    if [ -n "$default" ]; then
        read -r -p "$question [$default]: " answer
    else
        read -r -p "$question: " answer
    fi
    printf '%s' "${answer:-$default}"
}

ask_secret() {
    local question="$1" answer
    read -r -s -p "$question: " answer
    printf '\n' >&2
    printf '%s' "$answer"
}

# ── Shared: tools ────────────────────────────────────────────────────────────

check_this_mac() {
    [ "$(uname -s)" = "Darwin" ] || fail "This script is for macOS."
    [ "$(uname -m)" = "arm64" ] || fail "Tart needs an Apple silicon Mac."
    [ "$(id -u)" -ne 0 ] || fail "Run this as your normal user, not with sudo."
}

# Asks for this user's password once, with a prompt that says whose password it is, and keeps admin
# rights for the rest of the script, so sudo does not stop to ask again halfway through.
ask_for_admin_password() {
    [ -z "${admin_rights_kept:-}" ] || return 0
    local this_user
    this_user="$(id -un)"
    export SUDO_PROMPT="Password for $this_user (your login password on this Mac): "
    say "Asking for $this_user's password once, for the system settings"
    sudo -v || fail "$this_user needs to be an admin of this Mac (System Settings › Users & Groups)."
    # Renews the admin rights every minute until this script ends.
    ( while kill -0 "$$" 2>/dev/null; do sudo -n -v 2>/dev/null; sleep 60; done ) >/dev/null 2>&1 &
    admin_rights_kept=1
}

install_tools() {
    if command -v brew >/dev/null || [ -x /opt/homebrew/bin/brew ]; then
        note "Homebrew is already installed."
    else
        say "Installing Homebrew"
        /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    fi
    eval "$(/opt/homebrew/bin/brew shellenv)"

    if command -v tart >/dev/null; then
        note "Tart is already installed: $(tart --version 2>/dev/null || echo "version unknown")"
    else
        say "Installing Tart"
        # Tart moved from Cirrus Labs to github.com/openai/tart. Homebrew installs only from sources you
        # trust, so the script trusts exactly Tart and its network helper softnet, nothing else from there.
        brew tap openai/tools
        brew trust --formula openai/tools/tart
        brew trust --formula openai/tools/softnet
        brew install openai/tools/tart
    fi
    if command -v uv >/dev/null; then
        note "uv is already installed: $(uv --version 2>/dev/null || echo "version unknown")"
    else
        say "Installing uv (runs the node-agent with its own Python)"
        brew install uv
    fi
    mkdir -p "$log_folder" "$launch_agents_folder"
}

# Whether launchd has the service loaded (running, or waiting to be started again).
launch_agent_is_loaded() {
    launchctl print "gui/$(id -u)/$1" >/dev/null 2>&1
}

# Stops a service and loads it again from its plist. Stopping is not instant (trinity-core shuts its VM
# down first), and loading it while it is still stopping fails with "Bootstrap failed: 5: Input/output
# error", so this waits until it is gone, and tries loading a few times.
reload_launch_agent() {
    local label="$1" plist_file="$2" attempt
    launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
    wait_until "Waiting for $label to stop" 120 sh -c "! launchctl print gui/$(id -u)/$label" \
        || fail "$label did not stop within 2 minutes. See: launchctl print gui/$(id -u)/$label"
    for attempt in 1 2 3 4 5; do
        launchctl bootstrap "gui/$(id -u)" "$plist_file" 2>/dev/null && return
        sleep 3
    done
    launchctl bootstrap "gui/$(id -u)" "$plist_file" \
        || fail "macOS would not start $label. Over ssh, make sure this user is also logged in at the Mac itself
    (setup-mac-server.sh turns on automatic login), then run the script again."
}

# Writes a launchd agent that starts at login and is restarted whenever it stops, then makes sure it runs.
# Arguments: label, working folder, log file, what to do when it already runs with the same settings
# (keep: leave it running, such as the trinity-core VM; restart: its program changed, such as the
# node-agent after an update), then the program and its arguments.
install_launch_agent() {
    local label="$1" working_folder="$2" log_file="$3" when_unchanged="$4"
    shift 4
    local plist_file="$launch_agents_folder/$label.plist" program_arguments="" new_plist
    for argument in "$@"; do
        program_arguments+="        <string>$argument</string>"$'\n'
    done
    new_plist="$(cat <<EOF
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
    <key>StandardOutPath</key>
    <string>$log_file</string>
    <key>StandardErrorPath</key>
    <string>$log_file</string>
</dict>
</plist>
EOF
)"
    if [ -f "$plist_file" ] && [ "$(cat "$plist_file")" = "$new_plist" ] && launch_agent_is_loaded "$label"; then
        if [ "$when_unchanged" = "keep" ]; then
            note "$label already runs with these settings; it keeps running."
        else
            launchctl kickstart -k "gui/$(id -u)/$label"
            note "$label restarted."
        fi
        return
    fi
    printf '%s\n' "$new_plist" > "$plist_file"
    reload_launch_agent "$label" "$plist_file"
}

# Newer models do not say "MacBook" in hw.model, so a laptop is recognised by its battery.
is_laptop() {
    pmset -g batt | grep -q InternalBattery
}

# The server settings come from setup-mac-server.sh. This only checks the ones Trinity cannot do without,
# so a Mac that skipped it is noticed now instead of after the first power failure.
check_server_settings() {
    step "Checking this Mac's server settings (setup/setup-mac-server.sh)"
    local missing_settings=()
    pmset -g | awk '$1 == "sleep" { exit ($2 == 0 ? 0 : 1) }' || missing_settings+=("it may sleep")
    pmset -g | awk '$1 == "autorestart" { exit ($2 == 1 ? 0 : 1) }' || missing_settings+=("it does not start again after a power failure")
    [ "$(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null)" = "$(id -un)" ] \
        || missing_settings+=("it does not log in as $(id -un) by itself")
    if [ "${#missing_settings[@]}" -eq 0 ]; then
        note "Never sleeps, starts again after a power failure, logs in by itself."
    elif is_laptop; then
        note "This is a laptop (a test setup), so its server settings are not checked."
    else
        local missing_setting
        for missing_setting in "${missing_settings[@]}"; do
            warn "This Mac is not set up as a server: $missing_setting."
        done
        note "Run setup/setup-mac-server.sh, which fixes these."
    fi
}

# Downloads the Ubuntu image unless this Mac already has it.
get_ubuntu_image() {
    # The plain table, not JSON: the JSON writes the name with escaped slashes (ghcr.io\/...).
    if tart list --source oci 2>/dev/null | awk 'NR > 1 { print $2 }' | grep -qxF "$ubuntu_image"; then
        note "The Ubuntu image is already downloaded ($ubuntu_image)."
    else
        note "Downloading $ubuntu_image (several GB; Tart shows the progress)."
        tart pull "$ubuntu_image"
    fi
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
    if [ "$network_interface" = "nat" ]; then
        fail "$core_virtual_machine_name has no working network. Check this Mac's internet connection (and VPN), then run the script again."
    fi
    fail "$core_virtual_machine_name has no working network on $network_interface. Bridging over Wi-Fi often fails:
    on the Mac Studio use its Ethernet port; on a laptop, run the script again and type nat."
}

# Whether trinity-core can download (Docker and the images come from the internet).
core_can_reach_internet() {
    tart exec "$core_virtual_machine_name" getent hosts ports.ubuntu.com
}

set_up_core() {
    ask_for_admin_password
    total_steps=8
    step "Installing the tools (Homebrew, Tart, uv)"
    install_tools

    step "Choosing the network"
    local network_interface network_option suggested_network="en0"
    if [ -f "$core_network_file" ] && tart list --format json | grep -q "\"Name\" *: *\"$core_virtual_machine_name\""; then
        # An update: keep what was chosen at the install. To choose again, delete the file and run core.
        network_interface="$(cat "$core_network_file")"
        note "Keeping the network chosen at the install: $network_interface (saved in $core_network_file)."
    else
        note "On the Mac Studio: en0 (Ethernet). trinity-core then joins the office network directly (bridged),"
        note "so browsers and the other Macs reach it."
        note "Testing on one Mac (a laptop): nat. Only this Mac can then reach trinity-core."
        # Laptops are on Wi-Fi, where bridging usually fails, so they suggest nat. Press Enter to accept.
        if is_laptop; then
            suggested_network="nat"
            note "This is a laptop, so nat is suggested."
        fi
        network_interface="$(ask "Network interface to bridge to, or nat" "$suggested_network")"
        mkdir -p "$trinity_home"
        printf '%s\n' "$network_interface" > "$core_network_file"
    fi
    if [ "$network_interface" = "nat" ]; then
        network_option=""
    else
        network_option="--net-bridged=$network_interface"
    fi

    step "Getting the $core_virtual_machine_name VM"
    if tart list --format json | grep -q "\"Name\" *: *\"$core_virtual_machine_name\""; then
        note "$core_virtual_machine_name already exists; keeping it and its data."
    else
        get_ubuntu_image
        tart clone "$core_virtual_machine_image" "$core_virtual_machine_name"
        tart set "$core_virtual_machine_name" \
            --cpu "$core_virtual_machine_cpu_cores" \
            --memory "$core_virtual_machine_memory_in_megabytes" \
            --disk-size "$core_virtual_machine_disk_in_gigabytes"
    fi

    step "Starting $core_virtual_machine_name, and again at every login"
    install_launch_agent "com.trinity.core-vm" "$trinity_home" "$log_folder/core-vm.log" keep \
        "$(command -v tart)" run "$core_virtual_machine_name" --no-graphics ${network_option:+"$network_option"}

    step "Waiting for Tart's guest agent inside the VM (tart exec)"
    wait_until "Waiting for the guest agent" 180 tart exec "$core_virtual_machine_name" true \
        || fail "tart exec does not work in $core_virtual_machine_name, so the setup cannot continue."

    step "Waiting for $core_virtual_machine_name to get an address and reach the internet"
    core_ip_address=""
    wait_until "Waiting for an address" 180 find_core_ip_address || fail_without_network
    note "Address: $core_ip_address"
    [ "$network_interface" = "nat" ] || note "Ask IT to reserve this address for trinity-core, so it never changes."
    wait_until "Checking the internet connection" 60 core_can_reach_internet || fail_without_network

    step "Copying Trinity into the VM (/opt/trinity)"
    # COPYFILE_DISABLE: no macOS ._ files in the copy. deploy/.env is never copied: the VM keeps its own.
    COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -C "$trinity_folder" -czf - \
        --exclude node_modules --exclude .next --exclude .venv --exclude __pycache__ \
        --exclude .pytest_cache --exclude .env \
        backend frontend deploy db setup \
        | tart exec -i "$core_virtual_machine_name" sudo bash -c 'mkdir -p /opt/trinity && tar --warning=no-unknown-keyword -xzf - -C /opt/trinity'

    step "Installing the services inside the VM (it shows its own steps)"
    tart exec "$core_virtual_machine_name" sudo bash /opt/trinity/setup/setup-core-services.sh \
        --site-url "http://$core_ip_address"

    printf 'http://%s\n' "$core_ip_address" > "$core_address_file"

    local join_code
    join_code="$(tart exec "$core_virtual_machine_name" sudo sed -n 's/^NODE_JOIN_CODE=//p' /opt/trinity/deploy/.env)"
    [ -n "$join_code" ] || fail "Could not read the join code from $core_virtual_machine_name (/opt/trinity/deploy/.env)."

    say "Now this Mac joins Trinity as the first Mac, which runs instances too"
    set_up_node "http://$core_ip_address" "$join_code"

    say "Backing up the database every night"
    bash "$trinity_folder/setup/database-backup.sh" schedule

    say "All set. Next steps:"
    note "1. Open the setup link above and fill in your name, email and password (you become the admin)."
    note "2. On each other Mac, in the Trinity folder, run: setup/setup-mac.sh node"
    note "   It asks for the portal address and the join code:"
    note "     portal address  http://$core_ip_address"
    note "     join code       $join_code"
    note "   Both are also in the portal under Admin › Macs › Add Mac."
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

# Adds this Mac to Trinity with the join code. Sets node_id and agent_token.
join_trinity() {
    local backend_url="$1" join_code="$2" node_name="$3" host reserved_cpu_cores=2 reserved_memory_in_gigabytes=8 reserved_disk_in_gigabytes=50
    host="${backend_url#*://}"
    host="${host%%/*}"
    host="${host%%:*}"
    find_own_ip_address "$host" || fail "Could not find this Mac's address on the network that reaches $host."
    note "This Mac's address: $own_ip_address (Trinity follows it by itself if it changes)"

    # trinity-core runs on this Mac, so its share is kept free for it, on top of what macOS needs.
    if tart list --format json 2>/dev/null | grep -q "\"Name\" *: *\"$core_virtual_machine_name\""; then
        reserved_cpu_cores=$((2 + core_virtual_machine_cpu_cores))
        reserved_memory_in_gigabytes=$((8 + core_virtual_machine_memory_in_megabytes / 1024))
        reserved_disk_in_gigabytes=$((50 + core_virtual_machine_disk_in_gigabytes))
        note "Keeping $reserved_cpu_cores cores, $reserved_memory_in_gigabytes GB memory and $reserved_disk_in_gigabytes GB disk free for macOS and $core_virtual_machine_name."
    fi

    local response_file answer_status
    response_file="$(mktemp)"
    while true; do
        answer_status="$(curl --silent --output "$response_file" --write-out '%{http_code}' --max-time 20 \
            --header "Content-Type: application/json" \
            --data "{\"join_code\": \"$join_code\", \"name\": \"$node_name\",
                     \"agent_url\": \"http://$own_ip_address:$node_agent_port\", \"public_address\": \"$own_ip_address\",
                     \"reserved_cpu_cores\": $reserved_cpu_cores,
                     \"reserved_memory_in_gigabytes\": $reserved_memory_in_gigabytes,
                     \"reserved_disk_in_gigabytes\": $reserved_disk_in_gigabytes}" \
            "$backend_url/api/nodes/join")" || true
        case "$answer_status" in
            201) break ;;
            409) node_name="$(ask "A Mac named $node_name is already in Trinity. Another name for this one")" ;;
            401) rm -f "$response_file"; fail "The portal refused the join code. Copy it again from Admin › Macs › Add Mac." ;;
            422) rm -f "$response_file"; fail "The portal refused these details: $(cat "$response_file" 2>/dev/null)" ;;
            *) rm -f "$response_file"; fail "Could not reach the portal at $backend_url (answer: ${answer_status:-none})." ;;
        esac
    done
    node_id="$(plutil -extract node.id raw -o - "$response_file")"
    agent_token="$(plutil -extract agent_token raw -o - "$response_file")"
    rm -f "$response_file"
    note "Added to Trinity as $node_name."
}

# Sets instance_network_interface: the network instances' VMs join, bridged (en0), or empty for private.
# Asked once; running the script again (an update) keeps the answer saved in the node-agent's settings.
choose_instance_network() {
    step "Choosing how instances on this Mac are reached"
    if [ -f "$node_agent_folder/.env" ] && grep -q '^BRIDGED_NETWORK_INTERFACE=' "$node_agent_folder/.env"; then
        instance_network_interface="$(sed -n 's/^BRIDGED_NETWORK_INTERFACE=//p' "$node_agent_folder/.env")"
        note "Keeping the choice made before: ${instance_network_interface:-private}."
        return
    fi
    note "en0 (Ethernet, bridged): each instance gets its own address on the office network. People reach"
    note "  it directly (ssh admin@<address>, web apps at http://<address>:<port>). Needs the network to"
    note "  give addresses to the VMs. Its firewall lets in only ssh until the owner opens a port."
    note "private: instances are on a network inside this Mac. ssh goes through the trinity-jump account,"
    note "  and others cannot open web apps in them."
    local suggested_network="private" ethernet_address
    ethernet_address="$(ipconfig getifaddr en0 2>/dev/null || true)"
    if ! is_laptop && [ -n "$ethernet_address" ]; then
        suggested_network="en0"
    fi
    local answer
    answer="$(ask "Network for instances: en0 or private" "$suggested_network")"
    case "$answer" in
        private) instance_network_interface="" ;;
        en[0-9]*) instance_network_interface="$answer" ;;
        *) fail "Type a network interface such as en0, or private." ;;
    esac
}

# Arguments, only when "core" continues here on Mac #1: the portal address and the join code.
set_up_node() {
    local backend_url="${1:-}" join_code="${2:-}"
    ask_for_admin_password
    step_number=0
    total_steps=7
    step "Installing the tools (Homebrew, Tart, uv)"
    install_tools

    step "Joining Trinity"
    local node_id="" agent_token="" saved_backend_url=""
    if [ -f "$node_agent_folder/.env" ]; then
        saved_backend_url="$(sed -n 's/^BACKEND_URL=//p' "$node_agent_folder/.env")"
        node_id="$(sed -n 's/^NODE_ID=//p' "$node_agent_folder/.env")"
        agent_token="$(sed -n 's/^AGENT_TOKEN=//p' "$node_agent_folder/.env")"
    fi
    if [ -z "$backend_url" ]; then
        # Mac #1 saved trinity-core's newest address; other Macs suggest the address they used before.
        local suggested_backend_url="$saved_backend_url"
        [ -f "$core_address_file" ] && suggested_backend_url="$(cat "$core_address_file")"
        note "The portal address and join code are in the portal: Admin › Macs › Add Mac."
        backend_url="$(ask "Portal address, for example http://192.168.1.50" "$suggested_backend_url")"
        backend_url="${backend_url%/}"
    fi

    # Running the script again keeps the Mac it already is: to install a newer version, or after
    # trinity-core got a new address (the saved id and token still work at the new address).
    if [ -n "$node_id" ] && backend_accepts_node "$backend_url" "$node_id" "$agent_token"; then
        note "This Mac is already in Trinity (id $node_id); keeping it."
        [ "$backend_url" = "$saved_backend_url" ] || note "Its portal address changes from $saved_backend_url to $backend_url."
    else
        [ -n "$join_code" ] || join_code="$(ask "Join code (press Enter if an admin added this Mac by hand)")"
        join_code="$(printf '%s' "$join_code" | tr -d '[:space:]')"
        if [ -n "$join_code" ]; then
            [[ "$join_code" =~ ^[A-Za-z0-9_-]+$ ]] || fail "That does not look like a join code. Copy it again from Admin › Macs › Add Mac."
            join_trinity "$backend_url" "$join_code" "$(suggest_node_name)"
        else
            node_id="$(ask "This Mac's id")"
            agent_token="$(ask_secret "This Mac's agent token (not shown while typing)")"
            backend_accepts_node "$backend_url" "$node_id" "$agent_token" \
                || fail "The portal at $backend_url does not accept this id and token. Copy them again from Admin › Macs."
            note "The portal accepted this Mac's id and token."
        fi
    fi

    step "Getting the Ubuntu image for instances"
    note "Done now, so the first person who creates an instance does not wait for it."
    get_ubuntu_image

    local instance_network_interface=""
    choose_instance_network
    install_node_agent "$backend_url" "$node_id" "$agent_token" "$instance_network_interface"
    # Bridged instances have their own address, so ssh reaches them directly, without the jump account.
    if [ -n "$instance_network_interface" ]; then
        remove_jump_account
    else
        set_up_jump_account "$backend_url" "$node_id" "$agent_token"
    fi
    check_server_settings

    say "Done. Within a minute this Mac shows as online in Admin › Macs."
    note "Keep this user logged in (System Settings › Users & Groups › Automatically log in as),"
    note "because the node-agent and the VMs run in this user's session."
    note "Node-agent log: $log_folder/node-agent.log"
}

# The portal (trinity-core) calls the node-agent on port 7070. With the macOS firewall on, macOS asks
# once whether python may accept connections; a "Deny" (or nobody there to answer) blocks every call,
# while the Mac still looks online because its own reports go out. So the script allows it up front.
allow_node_agent_through_firewall() {
    local firewall="/usr/libexec/ApplicationFirewall/socketfilterfw" python_program
    if ! "$firewall" --getglobalstate | grep -q "enabled"; then
        return
    fi
    # The real program behind the venv's python link: the firewall decides per program file.
    python_program="$("$node_agent_folder/.venv/bin/python" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
    say "Letting the node-agent through the macOS firewall"
    sudo "$firewall" --add "$python_program" >/dev/null
    sudo "$firewall" --unblockapp "$python_program" >/dev/null
    if "$firewall" --getblockall | grep -q "enabled"; then
        warn "The firewall blocks all incoming connections, so the portal cannot reach this Mac.
    Turn off 'Block all incoming connections' in System Settings › Network › Firewall › Options."
    fi
}

install_node_agent() {
    local backend_url="$1" node_id="$2" agent_token="$3" instance_network_interface="$4"

    step "Installing the node-agent in $node_agent_folder"
    mkdir -p "$node_agent_folder"
    rsync -a --delete --exclude .venv --exclude .env --exclude __pycache__ \
        "$trinity_folder/node-agent/" "$node_agent_folder/"
    (cd "$node_agent_folder" && uv sync --frozen --no-dev)

    (
        umask 077
        cat > "$node_agent_folder/.env" <<EOF
BACKEND_URL=$backend_url
NODE_ID=$node_id
AGENT_TOKEN=$agent_token
# Empty: instances on a network inside this Mac (private). en0: bridged, each with its own address.
# Applies to instances started from now on; running ones keep their network until they are restarted.
BRIDGED_NETWORK_INTERFACE=$instance_network_interface
EOF
    )

    allow_node_agent_through_firewall

    say "Starting the node-agent, and again at every login"
    install_launch_agent "com.trinity.node-agent" "$node_agent_folder" "$log_folder/node-agent.log" restart \
        "$node_agent_folder/.venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port "$node_agent_port" --no-access-log

    if wait_until "Waiting for the node-agent to answer" 60 curl --fail --silent --output /dev/null \
            --header "Authorization: Bearer $agent_token" "http://localhost:$node_agent_port/status"; then
        note "The node-agent answers on port $node_agent_port."
    else
        warn "The node-agent does not answer yet. See $log_folder/node-agent.log"
    fi
}

set_up_jump_account() {
    local backend_url="$1" node_id="$2" agent_token="$3"

    step "Setting up the $jump_username account that ssh passes through"
    note "It cannot log in or run anything: it only forwards each person to port 22 of their own running VMs."
    note "Its keys come live from the portal, so new keys work at once and disabled people are locked out."

    if ! id "$jump_username" >/dev/null 2>&1; then
        sudo sysadminctl -addUser "$jump_username" -fullName "Trinity jump" \
            -shell /usr/bin/false -password "$(openssl rand -hex 32)"
        sudo dscl . -create "/Users/$jump_username" IsHidden 1
    fi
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

    grep -q "^Include /etc/ssh/sshd_config.d/\*" /etc/ssh/sshd_config \
        || warn "/etc/ssh/sshd_config does not include sshd_config.d; add: Include /etc/ssh/sshd_config.d/*"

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

    if ! sudo sshd -t; then
        sudo rm -f "$jump_sshd_settings"
        fail "sshd rejected the $jump_username settings, so they were removed again."
    fi
    # The rules must apply to the jump account only, never to anyone else who uses ssh on this Mac.
    local jump_rules other_user_rules
    jump_rules="$(sudo sshd -T -C "user=$jump_username,host=check,addr=127.0.0.1")"
    other_user_rules="$(sudo sshd -T -C "user=$(id -un),host=check,addr=127.0.0.1")"
    if ! grep -qi '^forcecommand /usr/bin/false' <<<"$jump_rules" \
            || grep -qi '^forcecommand /usr/bin/false' <<<"$other_user_rules"; then
        sudo rm -f "$jump_sshd_settings"
        fail "The $jump_username settings did not apply as expected, so they were removed again."
    fi

    if ! sudo systemsetup -getremotelogin 2>/dev/null | grep -q "On"; then
        sudo systemsetup -setremotelogin on 2>/dev/null \
            || warn "Turn on Remote Login by hand: System Settings › General › Sharing › Remote Login."
    fi
}

# On a Mac with bridged instances: removes the jump account and its ssh settings if an earlier run set
# them up (when this Mac's instances were still private), so no unused account stays on the Mac.
remove_jump_account() {
    step "Checking for the $jump_username account (not needed: instances have their own address)"
    if ! id "$jump_username" >/dev/null 2>&1 && [ ! -e "$jump_sshd_settings" ] \
            && [ ! -e "$jump_keys_command" ] && [ ! -e "$jump_keys_settings" ]; then
        note "There is no $jump_username account on this Mac."
        return
    fi
    note "Removing the $jump_username account and its ssh settings, left from an earlier setup."
    # The account goes first, so it never exists without the ssh rules that limit it.
    if id "$jump_username" >/dev/null 2>&1; then
        if dscl . -read /Groups/com.apple.access_ssh >/dev/null 2>&1; then
            sudo dseditgroup -o edit -d "$jump_username" -t user com.apple.access_ssh 2>/dev/null || true
        fi
        sudo sysadminctl -deleteUser "$jump_username" >/dev/null 2>&1 || true
        if id "$jump_username" >/dev/null 2>&1; then
            warn "Could not remove the $jump_username account, so its ssh settings stay in place.
    Remove it by hand: System Settings › Users & Groups (it is hidden: sudo sysadminctl -deleteUser $jump_username)."
            return
        fi
    fi
    sudo rm -f "$jump_sshd_settings" "$jump_keys_command" "$jump_keys_settings"
    sudo rmdir "$(dirname "$jump_keys_settings")" 2>/dev/null || true
    note "Removed."
}

# ── Start ────────────────────────────────────────────────────────────────────

check_this_mac
case "${1:-}" in
    core) set_up_core ;;
    node) set_up_node ;;
    *) fail "Usage: setup/setup-mac.sh core|node   (see the top of this file)" ;;
esac
