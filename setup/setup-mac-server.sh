#!/usr/bin/env bash
# Turns a Mac Studio into an always-on server for Trinity. Run it once on every Mac, before setup-mac.sh,
# as the user who will stay logged in on it (not root; it asks for your password when it needs admin rights).
#
#   setup/setup-mac-server.sh
#
# What it sets:
#   - a name for the Mac on the network (Trinity also uses it as the Mac's name in the portal)
#   - never sleeping (the display may), waking for network access, no Power Nap or Low Power Mode
#   - starting again by itself after a power failure, and restarting after a freeze
#   - logging in automatically after a start: the node-agent and the VMs run in this user's session
#   - Remote Login (ssh), making sure this user may still use it
#   - Screen Sharing, if you want it, to reach the desktop without a screen attached
#   - network time, and no automatic macOS updates (they restart the Mac and stop every VM)
# At the end it prints what IT needs to know: name, Ethernet hardware address, IP address, MDM status.
#
# Safe to run again: each setting is only changed when it is not already right.

set -euo pipefail

this_user="$(id -un)"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

# Numbered steps.
step_number=0
total_steps=9
step() {
    step_number=$((step_number + 1))
    printf '\n\033[1m==> Step %d of %d: %s\033[0m\n' "$step_number" "$total_steps" "$*"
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

# ask_yes_or_no "Question" "yes|no" → succeeds for yes.
ask_yes_or_no() {
    local answer
    answer="$(ask "$1 (yes/no)" "$2")"
    case "$answer" in
        y | yes | Y | Yes | YES) return 0 ;;
        *) return 1 ;;
    esac
}

# Newer models do not say "MacBook" in hw.model, so a laptop is recognised by its battery.
is_laptop() {
    pmset -g batt | grep -q InternalBattery
}

# The device of the Ethernet port (for example en0), empty when the Mac has none.
find_ethernet_device() {
    networksetup -listallhardwareports \
        | awk '/^Hardware Port: .*Ethernet/ { found = 1; next } found && /^Device:/ { print $2; exit }'
}

# ── Checks ───────────────────────────────────────────────────────────────────

check_this_mac() {
    [ "$(uname -s)" = "Darwin" ] || fail "This script is for macOS."
    [ "$(id -u)" -ne 0 ] || fail "Run this as your normal user, not with sudo."
    if is_laptop; then
        warn "This is a laptop. These settings are meant for the Mac Studios (no sleep, automatic login)."
        ask_yes_or_no "Change them on this laptop anyway?" "no" || exit 0
    fi
    ask_for_admin_password
}

# Asks for this user's password once, with a prompt that says whose password it is, and keeps admin
# rights for the rest of the script, so sudo does not stop to ask again halfway through.
ask_for_admin_password() {
    local this_user
    this_user="$(id -un)"
    export SUDO_PROMPT="Password for $this_user (your login password on this Mac): "
    say "Asking for $this_user's password once, for the system settings"
    sudo -v || fail "$this_user needs to be an admin of this Mac (System Settings › Users & Groups)."
    # Renews the admin rights every minute until this script ends.
    ( while kill -0 "$$" 2>/dev/null; do sudo -n -v 2>/dev/null; sleep 60; done ) >/dev/null 2>&1 &
}

# ── Settings ─────────────────────────────────────────────────────────────────

set_name() {
    step "Naming this Mac"
    note "Use a short name such as trinity-mac-1. The portal shows it, and the office network may too."
    local current_name new_name
    current_name="$(scutil --get LocalHostName 2>/dev/null || true)"
    new_name="$(ask "Name (letters, numbers and dashes)" "$current_name")"
    [[ "$new_name" =~ ^[A-Za-z][A-Za-z0-9-]{0,49}$ ]] \
        || fail "A name starts with a letter and has only letters, numbers and dashes (at most 50)."
    if [ "$new_name" = "$current_name" ] && [ "$(scutil --get ComputerName 2>/dev/null)" = "$new_name" ]; then
        note "Already named $new_name."
        return
    fi
    sudo scutil --set ComputerName "$new_name"
    sudo scutil --set LocalHostName "$new_name"
    sudo scutil --set HostName "$new_name"
    note "Named $new_name (reachable as $new_name.local on this network)."
}

set_power() {
    step "Never sleeping, and starting again after a power failure"
    # sleep 0: the Mac never sleeps (the VMs would stop answering). displaysleep 10: the screen may.
    # disksleep 0, standby 0, powernap 0, lowpowermode 0: nothing slows down or pauses the disks.
    # womp 1: wakes for network access. autorestart 1: starts by itself when the power comes back.
    sudo pmset -a sleep 0 displaysleep 10 disksleep 0 womp 1 autorestart 1
    # Not every Mac has these, so one it does not know is skipped.
    for optional_setting in "standby 0" "powernap 0" "tcpkeepalive 1" "lowpowermode 0"; do
        # shellcheck disable=SC2086  # the setting is a name and a value on purpose
        sudo pmset -a $optional_setting >/dev/null 2>&1 || true
    done
    # Restarts by itself when macOS freezes.
    sudo systemsetup -setrestartfreeze on >/dev/null 2>&1 || true
    note "$(pmset -g | awk '$1 == "sleep" || $1 == "autorestart" || $1 == "womp" { printf "%s %s  ", $1, $2 }')"
}

set_automatic_login() {
    step "Logging in as $this_user automatically after every start"
    note "The node-agent and the VMs run in $this_user's session, so after a power failure they only"
    note "start again once someone is logged in. Automatic login does that without anyone at the Mac."

    if fdesetup status 2>/dev/null | grep -q "FileVault is On"; then
        warn "FileVault is on, and macOS never logs in automatically while it is.
    After a power failure this Mac stops at the FileVault password and Trinity stays down on it
    until someone types the password at the Mac (or over Screen Sharing, which also needs a login).
    Either turn FileVault off (System Settings › Privacy & Security › FileVault), if IT allows it,
    or accept that someone must unlock the Mac after every power failure."
        return
    fi

    if [ "$(sudo defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null)" = "$this_user" ]; then
        note "Already logs in as $this_user automatically."
        return
    fi
    if ! ask_yes_or_no "Turn on automatic login for $this_user?" "yes"; then
        warn "Skipped. After a power failure, log in at the Mac to start Trinity again."
        return
    fi
    local password
    read -r -s -p "$this_user's login password (not shown while typing): " password
    printf '\n'
    dscl . -authonly "$this_user" "$password" 2>/dev/null || fail "That is not $this_user's login password."
    if sudo sysadminctl -autologin set -userName "$this_user" -password "$password" >/dev/null 2>&1; then
        note "Logs in as $this_user automatically from the next start."
    else
        warn "macOS refused (an MDM profile may forbid it). Set it by hand:
    System Settings › Users & Groups › Automatically log in as › $this_user."
    fi
    unset password
}

set_remote_login() {
    step "Turning on Remote Login (ssh)"
    if sudo systemsetup -getremotelogin 2>/dev/null | grep -q "On"; then
        note "Remote Login is already on."
    elif sudo systemsetup -setremotelogin on >/dev/null 2>&1 \
            || { sudo launchctl enable system/com.openssh.sshd \
                 && sudo launchctl bootstrap system /System/Library/LaunchDaemons/ssh.plist 2>/dev/null; }; then
        note "Remote Login is on."
    else
        warn "Could not turn on Remote Login from here (macOS may want Full Disk Access for Terminal).
    Turn it on by hand: System Settings › General › Sharing › Remote Login."
    fi
    # When Remote Login is limited to some users, this group lists them. setup-mac.sh adds trinity-jump to it,
    # so this user is added too: otherwise the admin could lock themselves out of ssh.
    if dscl . -read /Groups/com.apple.access_ssh >/dev/null 2>&1; then
        sudo dseditgroup -o edit -a "$this_user" -t user com.apple.access_ssh
        note "Remote Login is limited to some users; $this_user is one of them."
    fi
}

set_screen_sharing() {
    step "Screen Sharing (to see the desktop without a screen attached)"
    if sudo launchctl print system/com.apple.screensharing >/dev/null 2>&1; then
        note "Screen Sharing is already on."
        return
    fi
    if ! ask_yes_or_no "Turn on Screen Sharing?" "yes"; then
        note "Left off."
        return
    fi
    if sudo launchctl enable system/com.apple.screensharing \
            && sudo launchctl bootstrap system /System/Library/LaunchDaemons/com.apple.screensharing.plist 2>/dev/null; then
        note "Screen Sharing is on: from another Mac, Finder › Go › Connect to Server › vnc://$(scutil --get LocalHostName).local"
    else
        warn "Could not turn it on from here. Turn it on by hand: System Settings › General › Sharing › Screen Sharing."
    fi
}

set_time() {
    step "Keeping the clock right (network time)"
    sudo systemsetup -setusingnetworktime on >/dev/null 2>&1 \
        || warn "Could not turn on network time. System Settings › General › Date & Time › Set time automatically."
    note "Network time is on."
}

set_updates() {
    step "No automatic macOS updates (they restart the Mac and stop every VM)"
    local preferences=/Library/Preferences/com.apple.SoftwareUpdate
    # Still checks and downloads, so updating by hand at a quiet moment is quick.
    sudo defaults write "$preferences" AutomaticCheckEnabled -bool true
    sudo defaults write "$preferences" AutomaticDownload -bool true
    sudo defaults write "$preferences" AutomaticallyInstallMacOSUpdates -bool false
    # Small security fixes (XProtect and similar) install without restarting, so they stay on.
    sudo defaults write "$preferences" ConfigDataInstall -bool true
    sudo defaults write "$preferences" CriticalUpdateInstall -bool true
    note "macOS updates are downloaded but only installed when someone chooses to."
    note "An MDM profile from IT may override this."
}

check_network() {
    step "Checking the network"
    local ethernet_device ethernet_address
    ethernet_device="$(find_ethernet_device)"
    if [ -z "$ethernet_device" ]; then
        warn "This Mac has no Ethernet port. The Mac Studios should be on Ethernet, not Wi-Fi."
        return
    fi
    ethernet_address="$(ipconfig getifaddr "$ethernet_device" 2>/dev/null || true)"
    if [ -z "$ethernet_address" ]; then
        warn "The Ethernet port ($ethernet_device) has no address. Plug in the cable; Trinity needs Ethernet."
    else
        note "Ethernet ($ethernet_device): $ethernet_address"
    fi
    local wifi_device
    wifi_device="$(networksetup -listallhardwareports | awk '/^Hardware Port: Wi-Fi/ { found = 1; next } found && /^Device:/ { print $2; exit }')"
    if [ -n "$wifi_device" ] && [ -n "$(ipconfig getifaddr "$wifi_device" 2>/dev/null || true)" ] && [ -n "$ethernet_address" ]; then
        warn "Wi-Fi is also connected. Turn it off, so this Mac always uses Ethernet:
    networksetup -setairportpower $wifi_device off"
    fi
}

# ── Summary for IT ───────────────────────────────────────────────────────────

print_summary() {
    local ethernet_device ethernet_hardware_address="none" ethernet_address="none" managed="no" firewall
    ethernet_device="$(find_ethernet_device)"
    if [ -n "$ethernet_device" ]; then
        ethernet_hardware_address="$(ifconfig "$ethernet_device" 2>/dev/null | awk '/ether / { print $2; exit }')"
        ethernet_address="$(ipconfig getifaddr "$ethernet_device" 2>/dev/null || echo "none")"
    fi
    if profiles status -type enrollment 2>/dev/null | grep -q "MDM enrollment: Yes"; then
        managed="yes (IT manages this Mac: ask them for the ports below)"
    fi
    firewall="off"
    /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>/dev/null | grep -q "enabled" \
        && firewall="on (setup-mac.sh lets the node-agent through)"

    say "Done. What IT needs to know about this Mac"
    note "Name:                      $(scutil --get LocalHostName)"
    note "Ethernet hardware address: $ethernet_hardware_address"
    note "Current IP address:        $ethernet_address"
    note "Managed by MDM:            $managed"
    note "macOS firewall:            $firewall"
    note "Incoming ports Trinity needs: 22 (ssh to the VMs) and 7070 (the node-agent, from trinity-core only)."
    note "Mac #1 also runs trinity-core, a VM with its own hardware address on the same Ethernet port:"
    note "the port must accept a second device, and trinity-core needs a reserved IP address."
    say "Next: setup/setup-mac.sh core on Mac #1, setup/setup-mac.sh node on the others."
}

# ── Start ────────────────────────────────────────────────────────────────────

check_this_mac
set_name
set_power
set_automatic_login
set_remote_login
set_screen_sharing
set_time
set_updates
check_network
print_summary
