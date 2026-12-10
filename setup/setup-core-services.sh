#!/usr/bin/env bash
# Installs and starts Trinity's central services inside the trinity-core Linux VM (Ubuntu).
#
# setup-mac.sh (on Mac #1) copies the Trinity folder to /opt/trinity in the VM and runs this as root:
#   bash /opt/trinity/setup/setup-core-services.sh --site-url http://192.168.1.50
#
# At the end it prints the setup link for the first admin, who fills in their name, email and password there.
# Safe to run again, for example after copying a newer version of Trinity: it keeps the existing
# passwords and data, rebuilds the images and runs new migrations.

set -euo pipefail

# shellcheck source=lib/common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
deploy_folder="$trinity_folder/deploy"
environment_file="$deploy_folder/.env"
site_url=""

show_usage() {
    cat <<'USAGE'
Installs and starts Trinity's central services inside trinity-core (setup-mac.sh core runs it).

Usage: sudo bash /opt/trinity/setup/setup-core-services.sh --site-url URL [options]

  --site-url URL   The portal's address, for example http://192.168.1.50

Options:
  -y, --yes   Accepted for setup-mac.sh; this script asks nothing.
  -h, --help  Show this help.
USAGE
}

check_script_arguments() {
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --site-url)
                [ "$#" -ge 2 ] || reject_arguments "--site-url needs the address, for example http://192.168.1.50"
                site_url="${2%/}"
                shift 2
                ;;
            *) reject_arguments "Unknown option: $1" ;;
        esac
    done
    [ -n "$site_url" ] || reject_arguments "Say the portal's address with --site-url."
}

compose() { docker compose --project-directory "$deploy_folder" --file "$deploy_folder/docker-compose.yml" "$@"; }

# ── Docker ───────────────────────────────────────────────────────────────────

install_docker() {
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install --yes docker.io docker-compose-v2 openssl curl
}

set_up_docker() {
    step "Docker"
    if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
        success "Docker is already installed ($(docker --version | sed 's/,.*//'))"
    else
        run "Installing Docker (Ubuntu's own packages)" install_docker
    fi
    run "Starting Docker, and again at every start of trinity-core" systemctl enable --now docker
}

# ── Settings and secrets (deploy/.env) ───────────────────────────────────────

# Hex only, so the values are safe inside database URLs.
random_secret() { openssl rand -hex 32; }

base64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }

# A Supabase Auth api key: a token with the given role, signed with the JWT secret, without expiry.
signed_api_key() {
    local role="$1" jwt_secret="$2" header payload signature
    header="$(printf '{"alg":"HS256","typ":"JWT"}' | base64url)"
    payload="$(printf '{"role":"%s","iss":"trinity","iat":%s}' "$role" "$(date +%s)" | base64url)"
    signature="$(printf '%s.%s' "$header" "$payload" | openssl dgst -sha256 -hmac "$jwt_secret" -binary | base64url)"
    printf '%s.%s.%s' "$header" "$payload" "$signature"
}

set_setting() {
    local name="$1" value="$2"
    if grep -q "^$name=" "$environment_file"; then
        sed -i "s|^$name=.*|$name=$value|" "$environment_file"
    else
        printf '%s=%s\n' "$name" "$value" >>"$environment_file"
    fi
}

create_environment_file() {
    local jwt_secret
    jwt_secret="$(random_secret)"
    (
        umask 077
        cat >"$environment_file" <<EOF
# Created by setup-core-services.sh. Keep this file secret and keep a copy somewhere safe:
# without it the database passwords and login keys are lost.
SITE_URL=$site_url
TRINITY_SITE_ADDRESS=:80
POSTGRES_PASSWORD=$(random_secret)
TRINITY_BACKEND_DATABASE_PASSWORD=$(random_secret)
SUPABASE_AUTH_DATABASE_PASSWORD=$(random_secret)
JWT_SECRET=$jwt_secret
SUPABASE_ANON_KEY=$(signed_api_key anon "$jwt_secret")
SUPABASE_SERVICE_ROLE_KEY=$(signed_api_key service_role "$jwt_secret")
EOF
    )
}

set_up_settings() {
    step "Settings and secrets"
    if [ -f "$environment_file" ]; then
        success "Keeping the existing deploy/.env and its passwords"
        if [ "$(sed -n 's/^SITE_URL=//p' "$environment_file")" != "$site_url" ]; then
            set_setting SITE_URL "$site_url"
            success "Portal address updated to $site_url"
        fi
    else
        create_environment_file
        success "Created deploy/.env with new passwords and keys (only root can read it)"
    fi
    # New installs, and installs from before the setup page, get a code for the first-admin link.
    grep -q "^FIRST_ADMIN_SETUP_CODE=." "$environment_file" || set_setting FIRST_ADMIN_SETUP_CODE "$(openssl rand -hex 16)"
    # The first join code for Macs. setup-mac.sh core reads it from here to join Mac #1 by itself.
    grep -q "^NODE_JOIN_CODE=." "$environment_file" || set_setting NODE_JOIN_CODE "$(openssl rand -hex 16)"
}

# ── Start everything ─────────────────────────────────────────────────────────

url_answers() {
    curl --fail --silent --output /dev/null --max-time 5 "$1"
}

start_services() {
    step "Building and starting the services"
    note "The first build takes 10 minutes or more; later ones only rebuild what changed."
    run "Building the portal and backend, and starting everything" compose up --detach --build

    step "Waiting for the services to answer"
    wait_until "Waiting for the backend" 300 url_answers http://localhost/api/health \
        || fail "The backend did not start within 5 minutes.
See inside trinity-core: cd $deploy_folder && sudo docker compose logs backend"
    # Creating the first admin asks Supabase Auth for the invite link.
    wait_until "Waiting for Supabase Auth" 300 url_answers http://localhost/auth/v1/health \
        || fail "Supabase Auth did not start within 5 minutes.
See inside trinity-core: cd $deploy_folder && sudo docker compose logs supabase-auth"

    step "Updating the database tables"
    run "Running the database migrations" compose exec -T backend alembic upgrade head
}

# ── First admin ──────────────────────────────────────────────────────────────

check_first_admin() {
    step "The first admin"
    if ! curl --fail --silent http://localhost/api/users/first-admin | grep '"is_needed":true' >/dev/null; then
        success "An admin already exists. Admins invite everyone else from the portal."
        return
    fi
    if [ "${TRINITY_NESTED:-0}" = "1" ]; then
        note "No admin yet: the setup link is shown at the end."
        return
    fi
    summary_start "Create the first admin (the link works once)"
    summary_row_private "Setup link" "$site_url/setup?code=$(sed -n 's/^FIRST_ADMIN_SETUP_CODE=//p' "$environment_file")"
    summary_end
}

# ── Start ────────────────────────────────────────────────────────────────────

total_steps=6
rerun_hint="Running it again is safe: it keeps the passwords and data."
start_script "setup-core-services" "Central services" "Installs the portal, backend and database inside trinity-core." "$@"
[ "$(id -u)" -eq 0 ] || fail "Run this as root: sudo bash $0 --site-url $site_url"

set_up_docker
set_up_settings
start_services
check_first_admin
[ "${TRINITY_NESTED:-0}" = "1" ] || say "Trinity's central services are running at $site_url"
finish
