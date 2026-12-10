#!/usr/bin/env bash
# Turns a Mac Studio into an always-on server for Trinity. Run it once on every Mac, before setup-mac.sh,
# as the user who will stay logged in on it (not root; it asks for your password when it needs admin rights).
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

# shellcheck source=lib/common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

this_user="$(id -un)"

show_usage() {
    cat <<'USAGE'
Turns this Mac into an always-on server for Trinity. Run it once on every Mac, before setup-mac.sh.

Usage: setup/setup-mac-server.sh [options]

Options:
  -y, --yes     Answer every question with its default (or the environment variable below).
                Automatic login is then skipped: it needs the password typed in.
      --dry-run Ask the questions and check the settings, but change nothing.
  -h, --help    Show this help.

Answers can be given ahead in environment variables:
  TRINITY_MAC_NAME          the Mac's name, for example trinity-mac-1
  TRINITY_AUTOMATIC_LOGIN   yes or no
  TRINITY_SCREEN_SHARING    yes or no

A log of every run is kept in ~/.trinity/logs/setup/.
USAGE
}

# Newer models do not say "MacBook" in hw.model, so a laptop is recognised by its battery.
is_laptop() {
    pmset -g batt | grep InternalBattery >/dev/null
}

# The device of a hardware port (for example en0 for "Ethernet"), empty when the Mac has none.
find_device_of_port() {
    networksetup -listallhardwareports \
        | awk -v port="$1" '/^Hardware Port: / { found = (index($0, port) > 0); next } found && /^Device:/ { print $2; exit }'
}

# ── Checks ───────────────────────────────────────────────────────────────────

check_this_mac() {
    say "Checking this Mac"
    [ "$(uname -s)" = "Darwin" ] || fail "This script is for macOS."
    [ "$(id -u)" -ne 0 ] || fail "Run this as your normal user, not with sudo.
The settings belong to the user who stays logged in on this Mac; the script asks for admin rights itself."
    success "macOS $(sw_vers -productVersion) on $(sysctl -n hw.model), user $this_user"
    if is_laptop; then
        warn "This is a laptop. These settings are meant for the Mac Studios (no sleep, automatic login)."
        ask_yes_or_no "Change them on this laptop anyway?" "no" || { note "Nothing changed."; exit 0; }
    fi
    keep_admin_rights
    success "Admin rights for $this_user"
}

# ── Settings ─────────────────────────────────────────────────────────────────

set_name() {
    step "Naming this Mac"
    note "Use a short name such as trinity-mac-1. The portal shows it, and the office network may too."
    local current_name new_name
    current_name="$(scutil --get LocalHostName 2>/dev/null || true)"
    while :; do
        new_name="$(ask "Name (letters, numbers and dashes)" "$current_name" TRINITY_MAC_NAME)"
        [[ "$new_name" =~ ^[A-Za-z][A-Za-z0-9-]{0,49}$ ]] && break
        [ "$assume_yes" -eq 0 ] && [ -z "${TRINITY_MAC_NAME:-}" ] \
            || fail "\"$new_name\" is not a valid name: it must start with a letter and have only letters, numbers and dashes (at most 50)."
        note "A name starts with a letter and has only letters, numbers and dashes (at most 50)."
    done
    if [ "$new_name" = "$current_name" ] && [ "$(scutil --get ComputerName 2>/dev/null)" = "$new_name" ]; then
        success "Already named $new_name"
        return
    fi
    run "Naming it $new_name" rename_this_mac "$new_name"
    note "Reachable as $new_name.local on this network."
}

rename_this_mac() {
    sudo scutil --set ComputerName "$1"
    sudo scutil --set LocalHostName "$1"
    sudo scutil --set HostName "$1"
}

set_power() {
    step "Never sleeping, and starting again after a power failure"
    # sleep 0: the Mac never sleeps (the VMs would stop answering). displaysleep 10: the screen may.
    # disksleep 0: the disks never pause. womp 1: wakes for network access.
    # autorestart 1: starts by itself when the power comes back.
    run "Never sleeping, waking for network access, starting after a power failure" \
        sudo pmset -a sleep 0 displaysleep 10 disksleep 0 womp 1 autorestart 1
    run "No standby, Power Nap or Low Power Mode" turn_off_optional_power_saving
    failure_message="Skipped: macOS may want Full Disk Access for Terminal to change it." \
        try "Restarting by itself when macOS freezes" sudo systemsetup -setrestartfreeze on
    [ "$dry_run" -eq 1 ] \
        || note "${style_dim}Now: $(pmset -g | awk '$1 == "sleep" || $1 == "autorestart" || $1 == "womp" { printf "%s %s   ", $1, $2 }')$style_reset"
}

# Not every Mac has these, so a setting it does not know is skipped.
turn_off_optional_power_saving() {
    local optional_setting
    for optional_setting in "standby 0" "powernap 0" "tcpkeepalive 1" "lowpowermode 0"; do
        # shellcheck disable=SC2086  # the setting is a name and a value on purpose
        sudo pmset -a $optional_setting 2>&1 || echo "(this Mac has no ${optional_setting% *} setting)"
    done
}

set_automatic_login() {
    step "Logging in as $this_user automatically after every start"
    note "The node-agent and the VMs run in $this_user's session, so after a power failure they only"
    note "start again once someone is logged in. Automatic login does that without anyone at the Mac."

    if fdesetup status 2>/dev/null | grep "FileVault is On" >/dev/null; then
        warn "FileVault is on, and macOS never logs in automatically while it is.
After a power failure this Mac stops at the FileVault password and Trinity stays down on it
until someone types the password at the Mac (or over Screen Sharing, which also needs a login).
Either turn FileVault off (System Settings › Privacy & Security › FileVault), if IT allows it,
or accept that someone must unlock the Mac after every power failure."
        return
    fi

    if [ "$(sudo defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null)" = "$this_user" ]; then
        success "Already logs in as $this_user automatically"
        return
    fi
    if ! ask_yes_or_no "Turn on automatic login for $this_user?" "yes" TRINITY_AUTOMATIC_LOGIN; then
        warn "Skipped. After a power failure, log in at the Mac to start Trinity again."
        return
    fi
    if [ "$dry_run" -eq 1 ]; then
        run "Turning on automatic login for $this_user" true
        return
    fi
    if [ "$assume_yes" -eq 1 ]; then
        warn "Skipped: automatic login needs $this_user's password typed in, which --yes cannot do.
Run this script again without --yes, or set it by hand:
System Settings › Users & Groups › Automatically log in as › $this_user."
        return
    fi
    local password
    password="$(ask_secret "$this_user's login password")"
    dscl . -authonly "$this_user" "$password" 2>/dev/null || fail "That is not $this_user's login password.
Run the script again to try once more (the steps already done are skipped)."
    # Not through run: the password would be in the logged command line.
    if sudo sysadminctl -autologin set -userName "$this_user" -password "$password" >>"$log_file" 2>&1; then
        success "Logs in as $this_user automatically from the next start"
    else
        warn "macOS refused (an MDM profile may forbid it). Set it by hand:
System Settings › Users & Groups › Automatically log in as › $this_user."
    fi
    unset password
}

set_remote_login() {
    step "Turning on Remote Login (ssh)"
    if sudo systemsetup -getremotelogin 2>/dev/null | grep "On" >/dev/null; then
        success "Remote Login is already on"
    else
        failure_message="Turn it on by hand: System Settings › General › Sharing › Remote Login.
(macOS may want Full Disk Access for Terminal to do it from here.)" \
            try "Turning on Remote Login" turn_on_remote_login
    fi
    # When Remote Login is limited to some users, this group lists them. setup-mac.sh may add trinity-jump to it,
    # so this user is added too: otherwise the admin could lock themselves out of ssh.
    if dscl . -read /Groups/com.apple.access_ssh >/dev/null 2>&1; then
        if dsmemberutil checkmembership -U "$this_user" -G com.apple.access_ssh 2>/dev/null | grep "is a member" >/dev/null; then
            success "Remote Login is limited to some users; $this_user is one of them"
        else
            run "Letting $this_user use Remote Login (it is limited to some users)" \
                sudo dseditgroup -o edit -a "$this_user" -t user com.apple.access_ssh
        fi
    fi
}

turn_on_remote_login() {
    sudo systemsetup -setremotelogin on \
        || { sudo launchctl enable system/com.openssh.sshd \
             && sudo launchctl bootstrap system /System/Library/LaunchDaemons/ssh.plist; }
}

set_screen_sharing() {
    step "Screen Sharing (to see the desktop without a screen attached)"
    if sudo launchctl print system/com.apple.screensharing >/dev/null 2>&1; then
        success "Screen Sharing is already on"
        return
    fi
    if ! ask_yes_or_no "Turn on Screen Sharing?" "yes" TRINITY_SCREEN_SHARING; then
        note "Left off."
        return
    fi
    failure_message="Turn it on by hand: System Settings › General › Sharing › Screen Sharing." \
        try "Turning on Screen Sharing" turn_on_screen_sharing
    if [ "$try_succeeded" -eq 1 ] && [ "$dry_run" -eq 0 ]; then
        note "From another Mac: Finder › Go › Connect to Server › vnc://$(scutil --get LocalHostName).local"
    fi
}

turn_on_screen_sharing() {
    sudo launchctl enable system/com.apple.screensharing
    sudo launchctl bootstrap system /System/Library/LaunchDaemons/com.apple.screensharing.plist
}

set_time() {
    step "Keeping the clock right (network time)"
    if sudo systemsetup -getusingnetworktime 2>/dev/null | grep "On" >/dev/null; then
        success "Network time is already on"
        return
    fi
    failure_message="Turn it on by hand: System Settings › General › Date & Time › Set time automatically." \
        try "Turning on network time" sudo systemsetup -setusingnetworktime on
}

software_update_preferences=/Library/Preferences/com.apple.SoftwareUpdate

set_updates() {
    step "No automatic macOS updates (they restart the Mac and stop every VM)"
    if [ "$(defaults read "$software_update_preferences" AutomaticallyInstallMacOSUpdates 2>/dev/null)" = "0" ] \
            && [ "$(defaults read "$software_update_preferences" AutomaticDownload 2>/dev/null)" = "1" ] \
            && [ "$(defaults read "$software_update_preferences" CriticalUpdateInstall 2>/dev/null)" = "1" ]; then
        success "Already downloads updates without installing them"
    else
        run "Downloading macOS updates, but installing them only when someone chooses to" set_update_preferences
    fi
    note "${style_dim}Small security fixes still install by themselves. An MDM profile from IT may override this.$style_reset"
}

set_update_preferences() {
    # Still checks and downloads, so updating by hand at a quiet moment is quick.
    sudo defaults write "$software_update_preferences" AutomaticCheckEnabled -bool true
    sudo defaults write "$software_update_preferences" AutomaticDownload -bool true
    sudo defaults write "$software_update_preferences" AutomaticallyInstallMacOSUpdates -bool false
    # Small security fixes (XProtect and similar) install without restarting, so they stay on.
    sudo defaults write "$software_update_preferences" ConfigDataInstall -bool true
    sudo defaults write "$software_update_preferences" CriticalUpdateInstall -bool true
}

check_network() {
    step "Checking the network"
    local ethernet_device ethernet_address wifi_device
    ethernet_device="$(find_device_of_port Ethernet)"
    if [ -z "$ethernet_device" ]; then
        warn "This Mac has no Ethernet port. The Mac Studios should be on Ethernet, not Wi-Fi."
        return
    fi
    ethernet_address="$(ipconfig getifaddr "$ethernet_device" 2>/dev/null || true)"
    if [ -z "$ethernet_address" ]; then
        warn "The Ethernet port ($ethernet_device) has no address. Plug in the cable: Trinity needs Ethernet."
        return
    fi
    success "Ethernet ($ethernet_device): $ethernet_address"
    wifi_device="$(find_device_of_port Wi-Fi)"
    if [ -n "$wifi_device" ] && [ -n "$(ipconfig getifaddr "$wifi_device" 2>/dev/null || true)" ]; then
        warn "Wi-Fi is also connected. Turn it off, so this Mac always uses Ethernet:
networksetup -setairportpower $wifi_device off"
    fi
}

# ── Summary for IT ───────────────────────────────────────────────────────────

print_summary() {
    local ethernet_device ethernet_hardware_address="none" ethernet_address="none" managed="no" firewall="off"
    ethernet_device="$(find_device_of_port Ethernet)"
    if [ -n "$ethernet_device" ]; then
        ethernet_hardware_address="$(ifconfig "$ethernet_device" 2>/dev/null | awk '/ether / { print $2; exit }')"
        ethernet_address="$(ipconfig getifaddr "$ethernet_device" 2>/dev/null || echo "none")"
    fi
    if profiles status -type enrollment 2>/dev/null | grep "MDM enrollment: Yes" >/dev/null; then
        managed="yes: ask IT for the ports below"
    fi
    /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>/dev/null | grep "enabled" >/dev/null \
        && firewall="on (setup-mac.sh lets the node-agent through)"

    summary_start "What IT needs to know about this Mac"
    summary_row "Name" "$(scutil --get LocalHostName)"
    summary_row "Ethernet hardware address" "$ethernet_hardware_address"
    summary_row "Current IP address" "$ethernet_address"
    summary_row "Managed by MDM" "$managed"
    summary_row "macOS firewall" "$firewall"
    summary_row "Incoming ports" "22 (ssh to the VMs), 7070 (node-agent, from trinity-core only)"
    summary_text ""
    summary_text "Mac #1 also runs trinity-core, a VM with its own hardware address on the same"
    summary_text "Ethernet port: the port must accept a second device, and trinity-core needs a"
    summary_text "reserved IP address."
    summary_end

    say "Next"
    note "Mac #1:      setup/setup-mac.sh core"
    note "Other Macs:  setup/setup-mac.sh node"
}

# ── Start ────────────────────────────────────────────────────────────────────

total_steps=8
dry_run_supported=1
start_script "setup-mac-server" "Mac server settings" "Turns this Mac into an always-on server for Trinity." "$@"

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
finish
