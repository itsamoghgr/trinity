#!/usr/bin/env bash
# Makes a new version of Trinity from main and puts it on GitHub, ready for setup/update.sh on the Macs.
# Run it on the developer's computer, from the Trinity folder, after the changes are committed and pushed.
#
#   setup/release.sh                       Asks what kind of version this is, runs the checks, makes it
#   setup/release.sh patch|minor|major     Without the question
#   setup/release.sh ... --skip-checks     Without the tests (only when they cannot run, for example no database)
#
# Versions are numbered MAJOR.MINOR.PATCH (semantic versioning), for example v0.1.0:
#   patch   only fixes, nothing new to learn                          0.1.0 -> 0.1.1
#   minor   new features; updating needs nothing more than update.sh  0.1.1 -> 0.2.0
#   major   updating needs extra steps, or something works differently 0.2.0 -> 1.0.0
#
# It writes the number into backend/pyproject.toml, node-agent/pyproject.toml and frontend/package.json
# (with their lock files), adds the version and its changes to frontend/release-notes.json (shown in
# Settings > About), commits that as "Release X.Y.Z", tags it vX.Y.Z and pushes both.

set -euo pipefail

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
release_notes_file="$trinity_folder/frontend/release-notes.json"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
note() { printf '    %s\n' "$*"; }
fail() { printf '\n\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

git_in_trinity() { git -C "$trinity_folder" "$@"; }

kind_of_version=""
run_checks=true
for argument in "$@"; do
    case "$argument" in
        patch | minor | major) kind_of_version="$argument" ;;
        --skip-checks) run_checks=false ;;
        *) fail "Usage: setup/release.sh [patch|minor|major] [--skip-checks]" ;;
    esac
done

# The newest numbered version, without the v. Older versions were named after the day (v2026.12.09);
# a first number of 1000 or more is such a date, not a version number, so those are left out.
newest_numbered_version() {
    git_in_trinity tag --list 'v*' --sort=-version:refname \
        | sed 's/^v//' \
        | awk -F. 'NF == 3 && $1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ && $3 ~ /^[0-9]+$/ && $1 < 1000 { print; exit }'
}

next_version() {
    local current_version="$1" kind="$2" major minor patch
    IFS=. read -r major minor patch <<<"$current_version"
    case "$kind" in
        patch) echo "$major.$minor.$((patch + 1))" ;;
        minor) echo "$major.$((minor + 1)).0" ;;
        major) echo "$((major + 1)).0.0" ;;
    esac
}

# Writes the version into a pyproject.toml and the project's own entry in its uv.lock.
set_python_project_version() {
    local project_folder="$1" project_name="$2" version="$3"
    python3 -I - "$project_folder" "$project_name" "$version" <<'PYTHON'
import pathlib
import re
import sys

project_folder, project_name, version = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]

pyproject_file = project_folder / "pyproject.toml"
pyproject_text, replaced_count = re.subn(r'(?m)^version = "[^"]*"', f'version = "{version}"', pyproject_file.read_text(), count=1)
if replaced_count != 1:
    sys.exit(f"No version line in {pyproject_file}")
pyproject_file.write_text(pyproject_text)

lock_file = project_folder / "uv.lock"
lock_text, replaced_count = re.subn(
    rf'(name = "{re.escape(project_name)}"\nversion = )"[^"]*"', rf'\g<1>"{version}"', lock_file.read_text(), count=1
)
if replaced_count != 1:
    sys.exit(f"No {project_name} entry in {lock_file}")
lock_file.write_text(lock_text)
PYTHON
}

# Puts the new version, its date and its changes at the top of frontend/release-notes.json.
add_release_notes() {
    local version="$1" changes="$2"
    python3 -I - "$release_notes_file" "$version" "$(date +%Y-%m-%d)" "$changes" <<'PYTHON'
import json
import pathlib
import sys

release_notes_file, version, released_on, changes = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
release_notes = json.loads(release_notes_file.read_text()) if release_notes_file.exists() else {"releases": []}
release_notes["releases"].insert(0, {
    "version": version,
    "released_on": released_on,
    "changes": [change for change in changes.splitlines() if change.strip()],
})
release_notes_file.write_text(json.dumps(release_notes, indent=2, ensure_ascii=False) + "\n")
PYTHON
}

say "Checking what would be released"
[ "$(git_in_trinity branch --show-current)" = "main" ] || fail "Switch to main first: versions are made from main."
[ -z "$(git_in_trinity status --porcelain)" ] || fail "There are changes that are not committed:
$(git_in_trinity status --short)"
git_in_trinity fetch --quiet --tags origin
[ "$(git_in_trinity rev-parse HEAD)" = "$(git_in_trinity rev-parse origin/main)" ] \
    || fail "main here and main on GitHub differ. Push (or pull) first: git push origin main"

# The changes are everything since the last version of any kind, so the first numbered version
# lists what came after the last dated one.
previous_version_tag="$(git_in_trinity tag --list 'v*' --sort=-creatordate | head -n 1)"
if [ -n "$previous_version_tag" ]; then
    [ "$(git_in_trinity rev-parse "$previous_version_tag^{commit}")" != "$(git_in_trinity rev-parse HEAD)" ] \
        || fail "Nothing new since $previous_version_tag."
    changes="$(git_in_trinity log --reverse --format='%s' "$previous_version_tag..HEAD" | grep -v '^Release [0-9]' || true)"
else
    changes="$(git_in_trinity log --reverse --format='%s' HEAD | grep -v '^Release [0-9]' || true)"
fi

current_version="$(newest_numbered_version)"
current_version="${current_version:-0.0.0}"

if [ -z "$kind_of_version" ]; then
    say "What kind of version is this? The last one is $current_version."
    note "1) patch  $(next_version "$current_version" patch)   only fixes"
    note "2) minor  $(next_version "$current_version" minor)   new features, updating needs only update.sh"
    note "3) major  $(next_version "$current_version" major)   updating needs extra steps, or things work differently"
    read -r -p "    Choose 1, 2 or 3: " choice
    case "$choice" in
        1 | patch) kind_of_version=patch ;;
        2 | minor) kind_of_version=minor ;;
        3 | major) kind_of_version=major ;;
        *) fail "Nothing was made." ;;
    esac
fi
version="$(next_version "$current_version" "$kind_of_version")"
tag="v$version"
! git_in_trinity rev-parse --quiet --verify "refs/tags/$tag" >/dev/null || fail "$tag already exists."

if [ "$run_checks" = true ]; then
    say "Running the backend tests"
    (cd "$trinity_folder/backend" && uv run pytest -q) || fail "The backend tests failed, so no version was made."
    say "Checking the portal (types and lint)"
    (cd "$trinity_folder/frontend" && npx tsc --noEmit && npx eslint .) || fail "The portal checks failed, so no version was made."
fi

say "Making $tag"
note "Changes since ${previous_version_tag:-the start}:"
printf '%s\n' "$changes" | sed 's/^/    - /'

set_python_project_version "$trinity_folder/backend" trinity-backend "$version"
set_python_project_version "$trinity_folder/node-agent" trinity-node-agent "$version"
(cd "$trinity_folder/frontend" && npm version "$version" --no-git-tag-version --allow-same-version >/dev/null)
add_release_notes "$version" "$changes"

git_in_trinity add backend/pyproject.toml backend/uv.lock node-agent/pyproject.toml node-agent/uv.lock \
    frontend/package.json frontend/package-lock.json frontend/release-notes.json
git_in_trinity commit --quiet --message "Release $version"
git_in_trinity tag --annotate "$tag" --message "Trinity $version

$(printf '%s\n' "$changes" | sed 's/^/- /')"
git_in_trinity push --quiet origin main
git_in_trinity push --quiet origin "$tag"

say "$tag is on GitHub."
note "On Mac #1:        cd ~/trinity && setup/update.sh"
note "Then other Macs:  cd ~/trinity && setup/update.sh"
