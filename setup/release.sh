#!/usr/bin/env bash
# Makes a new version of Trinity from main and puts it on GitHub, ready for setup/update.sh on the Macs.
# Run it on the developer's computer, from the Trinity folder, after the changes are committed and pushed.
#
#   setup/release.sh                 Runs the backend tests and the portal checks, then makes the version
#   setup/release.sh --skip-checks   Without the tests (only when they cannot run, for example no database)
#
# Versions are named after the day: v2026.12.10, then v2026.12.10.2 for a second one that day.
# The version's description lists the commits since the previous version.

set -euo pipefail

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
note() { printf '    %s\n' "$*"; }
fail() { printf '\n\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

git_in_trinity() { git -C "$trinity_folder" "$@"; }

run_checks=true
case "${1:-}" in
    "") ;;
    --skip-checks) run_checks=false ;;
    *) fail "Usage: setup/release.sh [--skip-checks]" ;;
esac

say "Checking what would be released"
[ "$(git_in_trinity branch --show-current)" = "main" ] || fail "Switch to main first: versions are made from main."
[ -z "$(git_in_trinity status --porcelain)" ] || fail "There are changes that are not committed:
$(git_in_trinity status --short)"
git_in_trinity fetch --quiet --tags origin
[ "$(git_in_trinity rev-parse HEAD)" = "$(git_in_trinity rev-parse origin/main)" ] \
    || fail "main here and main on GitHub differ. Push (or pull) first: git push origin main"

previous_version="$(git_in_trinity tag --list 'v*' --sort=-version:refname | head -n 1)"
if [ -n "$previous_version" ]; then
    [ "$(git_in_trinity rev-parse "$previous_version^{commit}")" != "$(git_in_trinity rev-parse HEAD)" ] \
        || fail "Nothing new since $previous_version."
    changes="$(git_in_trinity log --format='- %s' "$previous_version..HEAD")"
else
    changes="$(git_in_trinity log --format='- %s' HEAD)"
fi

if [ "$run_checks" = true ]; then
    say "Running the backend tests"
    (cd "$trinity_folder/backend" && uv run pytest -q) || fail "The backend tests failed, so no version was made."
    say "Checking the portal (types and lint)"
    (cd "$trinity_folder/frontend" && npx tsc --noEmit && npx eslint .) || fail "The portal checks failed, so no version was made."
fi

version="v$(date +%Y.%m.%d)"
version_number_today=1
while git_in_trinity rev-parse --quiet --verify "refs/tags/$version" >/dev/null; do
    version_number_today=$((version_number_today + 1))
    version="v$(date +%Y.%m.%d).$version_number_today"
done

say "Making $version"
note "Changes since ${previous_version:-the start}:"
printf '%s\n' "$changes" | sed 's/^/    /'
git_in_trinity tag --annotate "$version" --message "Trinity $version

$changes"
git_in_trinity push --quiet origin "$version"

say "$version is on GitHub."
note "On Mac #1:        cd ~/trinity && setup/update.sh"
note "Then other Macs:  cd ~/trinity && setup/update.sh"
