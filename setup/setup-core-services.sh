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

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
deploy_folder="$trinity_folder/deploy"
environment_file="$deploy_folder/.env"

site_url=""

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

step_number=0
total_steps=7  # Docker, settings, build, backend, Supabase Auth, database, first admin
step() {
    step_number=$((step_number + 1))
    printf '\n\033[1m==> Inside trinity-core, step %d of %d: %s\033[0m\n' "$step_number" "$total_steps" "$*"
}
fail() { printf '\n\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --site-url) site_url="${2%/}"; shift 2 ;;
        *) fail "Unknown option: $1" ;;
    esac
done
[ -n "$site_url" ] || fail "Usage: $0 --site-url URL"
[ "$(id -u)" -eq 0 ] || fail "Run this as root (sudo)."

compose() { docker compose --project-directory "$deploy_folder" --file "$deploy_folder/docker-compose.yml" "$@"; }

# ── Docker ───────────────────────────────────────────────────────────────────

step "Docker"
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
    say "Installing Docker (Ubuntu's own packages)"
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install --yes docker.io docker-compose-v2 openssl curl
fi
systemctl enable --now docker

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
        printf '%s=%s\n' "$name" "$value" >> "$environment_file"
    fi
}

step "Settings and secrets"
if [ ! -f "$environment_file" ]; then
    say "Creating deploy/.env with new passwords and keys"
    jwt_secret="$(random_secret)"
    umask 077
    cat > "$environment_file" <<EOF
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
    umask 022
else
    say "Keeping the existing deploy/.env; updating SITE_URL to $site_url"
    set_setting SITE_URL "$site_url"
fi
# New installs, and installs from before the setup page, get a code for the first-admin link.
grep -q "^FIRST_ADMIN_SETUP_CODE=." "$environment_file" || set_setting FIRST_ADMIN_SETUP_CODE "$(openssl rand -hex 16)"
# The first join code for Macs. setup-mac.sh core reads it from here to join Mac #1 by itself.
grep -q "^NODE_JOIN_CODE=." "$environment_file" || set_setting NODE_JOIN_CODE "$(openssl rand -hex 16)"

# ── Start everything ─────────────────────────────────────────────────────────

step "Building and starting the services (the first build takes 10 minutes or more; Docker shows each part)"
compose up --detach --build

wait_until_answering() {
    local name="$1" url="$2" service="$3" started_at=$SECONDS elapsed
    step "Waiting for $name to answer"
    while ! curl --fail --silent --output /dev/null "$url"; do
        elapsed=$((SECONDS - started_at))
        [ "$elapsed" -ge 300 ] && fail "$name did not start within 5 minutes. See: docker compose logs $service"
        printf '\r    Waiting… %d:%02d ' $((elapsed / 60)) $((elapsed % 60))
        sleep 2
    done
    elapsed=$((SECONDS - started_at))
    printf '\r    Answering after %d:%02d\n' $((elapsed / 60)) $((elapsed % 60))
}
wait_until_answering "the backend" http://localhost/api/health backend
# Creating the first admin asks Supabase Auth for the invite link.
wait_until_answering "Supabase Auth" http://localhost/auth/v1/health supabase-auth

step "Updating the database tables"
compose exec -T backend alembic upgrade head

# ── First admin ──────────────────────────────────────────────────────────────

step "The first admin"
if curl --fail --silent http://localhost/api/users/first-admin | grep -q '"is_needed":true'; then
    setup_code="$(sed -n 's/^FIRST_ADMIN_SETUP_CODE=//p' "$environment_file")"
    echo "Open this link to create the first admin (name, email and password). It works once:"
    printf '\n    %s/setup?code=%s\n' "$site_url" "$setup_code"
else
    echo "An admin already exists. Log in at $site_url; admins invite everyone else from the portal."
fi

say "Trinity's central services are running at $site_url"
