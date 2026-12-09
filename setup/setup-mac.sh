#!/usr/bin/env bash
# Sets up a Mac Studio for Trinity. Run it from the Trinity folder on that Mac, as the user who
# stays logged in on it (not root; it asks for your password when it needs admin rights).
#
#   setup/setup-mac.sh core    Mac #1 only, once: creates the trinity-core Linux VM and starts
#                              the portal, backend and database inside it, then prints the
#                              setup link where the first admin fills in their name, email and password.
#   setup/setup-mac.sh node    Every Mac, Mac #1 included: installs the node-agent (which creates
#                              the instances' VMs) and the trinity-jump account that ssh passes through.
#
# Order on Mac #1: core, then register the Mac in the portal (Admin › Macs), then node.
# On Mac #2 and #3: register each in the portal, then node.
# Both are safe to run again, for example to install a newer version of Trinity.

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

install_tools() {
    if command -v brew >/dev/null || [ -x /opt/homebrew/bin/brew ]; then
        note "Homebrew is already installed."
    else
        say "Installing Homebrew (it asks for your password)"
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

# Writes a launchd agent that starts at login and is restarted whenever it stops, then (re)starts it.
# Arguments: label, working folder, log file, then the program and its arguments.
install_launch_agent() {
    local label="$1" working_folder="$2" log_file="$3"
    shift 3
    local plist_file="$launch_agents_folder/$label.plist" program_arguments=""
    for argument in "$@"; do
        program_arguments+="        <string>$argument</string>"$'\n'
    done
    cat > "$plist_file" <<EOF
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
    launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$plist_file"
}

# Newer models do not say "MacBook" in hw.model, so a laptop is recognised by its battery.
is_laptop() {
    pmset -g batt | grep -q InternalBattery
}

keep_this_mac_awake() {
    step "Keeping this Mac awake and starting it again after a power cut (asks for your password)"
    if is_laptop; then
        note "This is a laptop (a test setup), so its sleep settings are left as they are."
        return
    fi
    sudo pmset -a sleep 0 disksleep 0 autorestart 1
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
    total_steps=8
    step "Installing the tools (Homebrew, Tart, uv)"
    install_tools

    step "Choosing the network"
    local network_interface network_option suggested_network="en0"
    note "On the Mac Studio: en0 (Ethernet). trinity-core then joins the office network directly (bridged),"
    note "so browsers and the other Macs reach it."
    note "Testing on one Mac (a laptop): nat. Only this Mac can then reach trinity-core."
    # Laptops are on Wi-Fi, where bridging usually fails, so they suggest nat. Press Enter to accept.
    if is_laptop; then
        suggested_network="nat"
        note "This is a laptop, so nat is suggested."
    fi
    network_interface="$(ask "Network interface to bridge to, or nat" "$suggested_network")"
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
    install_launch_agent "com.trinity.core-vm" "$trinity_home" "$log_folder/core-vm.log" \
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

    local mac_ip_address public_address
    if [ "$network_interface" = "nat" ]; then
        # Seen from inside trinity-core, this Mac is the first address of Tart's private network.
        mac_ip_address="${core_ip_address%.*}.1"
        public_address="localhost"
    else
        mac_ip_address="$(ipconfig getifaddr "$network_interface" || echo "<this Mac's address>")"
        public_address="$mac_ip_address"
    fi
    say "Done. Next steps:"
    note "1. Open the setup link above and fill in your name, email and password (you become the admin)"
    note "2. Admin › Macs › Register this Mac:"
    note "     agent URL       http://$mac_ip_address:$node_agent_port"
    note "     public address  $public_address"
    note "     reserve at least 6 cores, 16 GB memory and 130 GB disk: trinity-core uses"
    note "     $core_virtual_machine_cpu_cores cores, $((core_virtual_machine_memory_in_megabytes / 1024)) GB and $core_virtual_machine_disk_in_gigabytes GB of it."
    note "3. Run: setup/setup-mac.sh node"
}

# ── node: the node-agent and the trinity-jump account ────────────────────────

set_up_node() {
    total_steps=6
    step "Installing the tools (Homebrew, Tart, uv)"
    install_tools

    step "Connecting this Mac to Trinity"
    note "Register this Mac in the portal first (Admin › Macs). It shows the Mac's id and agent token once."
    local backend_url node_id agent_token suggested_backend_url=""
    [ -f "$core_address_file" ] && suggested_backend_url="$(cat "$core_address_file")"
    backend_url="$(ask "Portal address, for example http://192.168.1.50" "$suggested_backend_url")"
    backend_url="${backend_url%/}"
    node_id="$(ask "This Mac's id")"
    agent_token="$(ask_secret "This Mac's agent token (not shown while typing)")"

    # The jump-keys address needs this Mac's id and token, so it checks both before anything is installed.
    local check_status
    check_status="$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 10 \
        --header "Authorization: Bearer $agent_token" \
        "$backend_url/api/instances/ssh-jump-keys?node_id=$node_id")" || true
    case "$check_status" in
        200) note "The portal accepted this Mac's id and token." ;;
        401) fail "The portal does not accept this id and token. Copy them again from Admin › Macs." ;;
        *) fail "Could not reach the portal at $backend_url (answer: ${check_status:-none})." ;;
    esac

    step "Getting the Ubuntu image for instances"
    note "Done now, so the first person who creates an instance does not wait for it."
    get_ubuntu_image

    install_node_agent "$backend_url" "$node_id" "$agent_token"
    set_up_jump_account "$backend_url" "$node_id" "$agent_token"
    keep_this_mac_awake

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
    say "Letting the node-agent through the macOS firewall (asks for your password)"
    sudo "$firewall" --add "$python_program" >/dev/null
    sudo "$firewall" --unblockapp "$python_program" >/dev/null
    if "$firewall" --getblockall | grep -q "enabled"; then
        warn "The firewall blocks all incoming connections, so the portal cannot reach this Mac.
    Turn off 'Block all incoming connections' in System Settings › Network › Firewall › Options."
    fi
}

install_node_agent() {
    local backend_url="$1" node_id="$2" agent_token="$3"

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
EOF
    )

    allow_node_agent_through_firewall

    say "Starting the node-agent, and again at every login"
    install_launch_agent "com.trinity.node-agent" "$node_agent_folder" "$log_folder/node-agent.log" \
        "$node_agent_folder/.venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port "$node_agent_port"

    if wait_until "Waiting for the node-agent to answer" 60 curl --fail --silent --output /dev/null \
            --header "Authorization: Bearer $agent_token" "http://localhost:$node_agent_port/status"; then
        note "The node-agent answers on port $node_agent_port."
    else
        warn "The node-agent does not answer yet. See $log_folder/node-agent.log"
    fi
}

set_up_jump_account() {
    local backend_url="$1" node_id="$2" agent_token="$3"

    step "Setting up the $jump_username account that ssh passes through (asks for your password)"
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

# ── Start ────────────────────────────────────────────────────────────────────

check_this_mac
case "${1:-}" in
    core) set_up_core ;;
    node) set_up_node ;;
    *) fail "Usage: setup/setup-mac.sh core|node   (see the top of this file)" ;;
esac
