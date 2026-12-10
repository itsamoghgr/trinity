#!/usr/bin/env bash
# Makes a new version of Trinity from main and puts it on GitHub, ready for setup/update.sh on the Macs.
# Run it on the developer's computer, from the Trinity folder, after the changes are committed and pushed.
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

# shellcheck source=lib/common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/common.sh"

trinity_folder="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
release_notes_file="$trinity_folder/frontend/release-notes.json"

show_usage() {
    cat <<'USAGE'
Makes a new version of Trinity from main and puts it on GitHub, for setup/update.sh on the Macs.

Usage: setup/release.sh [patch|minor|major] [options]

  patch   only fixes, nothing new to learn                           0.1.0 -> 0.1.1
  minor   new features; updating needs nothing more than update.sh   0.1.1 -> 0.2.0
  major   updating needs extra steps, or something works differently 0.2.0 -> 1.0.0
  Without one, it asks.

Options:
      --skip-checks  Without the tests (only when they cannot run, for example no database).
      --dry-run      Show the version and its changes; make and push nothing.
  -y, --yes          Make it without asking for a final yes (the kind must then be given).
  -h, --help         Show this help.
USAGE
}

kind_of_version=""
run_checks=1
check_script_arguments() {
    local argument
    for argument in "$@"; do
        case "$argument" in
            patch | minor | major)
                [ -z "$kind_of_version" ] || reject_arguments "Say one kind of version, not two."
                kind_of_version="$argument"
                ;;
            --skip-checks) run_checks=0 ;;
            *) reject_arguments "Unknown: $argument" ;;
        esac
    done
    if [ "$assume_yes" -eq 1 ] && [ -z "$kind_of_version" ]; then
        reject_arguments "With --yes, say the kind of version: patch, minor or major."
    fi
}

git_in_trinity() { git -C "$trinity_folder" "$@"; }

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

# ── Steps ────────────────────────────────────────────────────────────────────

check_what_would_be_released() {
    step "Checking what would be released"
    [ "$(git_in_trinity branch --show-current)" = "main" ] || fail "Switch to main first: versions are made from main."
    [ -z "$(git_in_trinity status --porcelain)" ] || fail "There are changes that are not committed:
$(git_in_trinity status --short)"
    # Fetching changes nothing here, and a dry run needs to compare with GitHub too.
    local dry_run=0
    failure_message="Could not reach GitHub." run "Getting main and the versions from GitHub" git_in_trinity fetch --quiet --tags origin
    [ "$(git_in_trinity rev-parse HEAD)" = "$(git_in_trinity rev-parse origin/main)" ] \
        || fail "main here and main on GitHub differ. Push (or pull) first: git push origin main"
    success "main is committed and the same as on GitHub"
    [ -n "$(git_in_trinity config user.email || true)" ] \
        || fail "git does not know who you are, so it cannot commit the release.
Set it for this folder: git -C $trinity_folder config user.name \"Your Name\"; git -C $trinity_folder config user.email you@example.com"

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
    success "$(printf '%s\n' "$changes" | grep -c . | tr -d ' ') changes since ${previous_version_tag:-the start}"
}

choose_version() {
    step "Choosing the version number"
    current_version="$(newest_numbered_version)"
    current_version="${current_version:-0.0.0}"
    if [ -z "$kind_of_version" ]; then
        note "The last version is $current_version."
        note "patch  $(next_version "$current_version" patch)   only fixes"
        note "minor  $(next_version "$current_version" minor)   new features, updating needs only update.sh"
        note "major  $(next_version "$current_version" major)   updating needs extra steps, or things work differently"
        while :; do
            kind_of_version="$(ask "Kind of version: patch, minor or major" "")"
            case "$kind_of_version" in
                patch | minor | major) break ;;
            esac
            note "Type patch, minor or major."
        done
    fi
    version="$(next_version "$current_version" "$kind_of_version")"
    tag="v$version"
    ! git_in_trinity rev-parse --quiet --verify "refs/tags/$tag" >/dev/null || fail "$tag already exists."
    success "$current_version → $version ($kind_of_version)"
}

run_backend_tests() { (cd "$trinity_folder/backend" && uv run pytest -q); }
check_portal_types() { (cd "$trinity_folder/frontend" && npx tsc --noEmit); }
check_portal_lint() { (cd "$trinity_folder/frontend" && npx eslint .); }

# Every setup script must at least parse with the bash 3.2 that comes with macOS.
check_setup_scripts_parse() {
    local script_file
    for script_file in "$trinity_folder"/setup/*.sh "$trinity_folder"/setup/lib/*.sh; do
        /bin/bash -n "$script_file" || return 1
    done
}

check_setup_scripts_with_shellcheck() {
    (cd "$trinity_folder/setup" && shellcheck --external-sources --severity=warning ./*.sh lib/*.sh)
}

run_the_checks() {
    step "Running the checks"
    if [ "$run_checks" -eq 0 ]; then
        warn "Skipped (--skip-checks)."
        return
    fi
    failure_message="The backend tests failed, so no version was made." run "Backend tests" run_backend_tests
    failure_message="The portal's types are wrong, so no version was made." run "Portal types" check_portal_types
    failure_message="The portal's lint failed, so no version was made." run "Portal lint" check_portal_lint
    failure_message="A setup script does not parse, so no version was made." \
        run "Setup scripts parse with macOS's bash 3.2" check_setup_scripts_parse
    if command -v shellcheck >/dev/null; then
        failure_message="shellcheck found problems in the setup scripts, so no version was made." \
            run "Setup scripts pass shellcheck" check_setup_scripts_with_shellcheck
    else
        warn "shellcheck is not installed, so the setup scripts were only checked for parsing (brew install shellcheck)."
    fi
}

make_version() {
    step "Making $tag"
    summary_start "Changes in $version"
    local change
    while IFS= read -r change; do
        [ -z "$change" ] || summary_text "- $change"
    done <<<"$changes"
    summary_end
    ask_yes_or_no "Make $tag and push it to GitHub?" "yes" || fail "Nothing was made."

    on_failure=put_version_files_back \
        run "Writing $version into the backend" set_python_project_version "$trinity_folder/backend" trinity-backend "$version"
    on_failure=put_version_files_back \
        run "Writing $version into the node-agent" set_python_project_version "$trinity_folder/node-agent" trinity-node-agent "$version"
    on_failure=put_version_files_back run "Writing $version into the portal" \
        sh -c 'cd "$1" && npm version "$2" --no-git-tag-version --allow-same-version' sh "$trinity_folder/frontend" "$version"
    on_failure=put_version_files_back run "Adding the release notes (Settings › About)" add_release_notes "$version" "$changes"
    on_failure=put_version_files_back run "Committing \"Release $version\" and tagging $tag" commit_and_tag
    [ "$dry_run" -eq 1 ] || rerun_hint="The release commit and $tag exist only here so far. Push them: git push origin main $tag"
}

version_files=(backend/pyproject.toml backend/uv.lock node-agent/pyproject.toml node-agent/uv.lock
    frontend/package.json frontend/package-lock.json frontend/release-notes.json)

# A step of making the version failed: the files go back as they were, so nothing half-made stays behind.
# The commit and tag are made last, so neither exists yet (a failed tag after the commit is undone too).
put_version_files_back() {
    if [ "$(git_in_trinity log -1 --format=%s)" = "Release $version" ]; then
        git_in_trinity reset --quiet --hard HEAD~1
    fi
    git_in_trinity tag --delete "$tag" >/dev/null 2>&1 || true
    git_in_trinity reset --quiet -- "${version_files[@]}" 2>/dev/null || true
    git_in_trinity checkout --quiet -- "${version_files[@]}" 2>/dev/null || true
    fail "No version was made: the version numbers and release notes were put back as they were."
}

commit_and_tag() {
    git_in_trinity add "${version_files[@]}"
    git_in_trinity commit --quiet --message "Release $version"
    git_in_trinity tag --annotate "$tag" --message "Trinity $version

$(printf '%s\n' "$changes" | sed 's/^/- /')"
}

push_version() {
    step "Putting $tag on GitHub"
    run "Pushing main" git_in_trinity push --quiet origin main
    run "Pushing $tag" git_in_trinity push --quiet origin "$tag"
    [ "$dry_run" -eq 0 ] || return 0
    summary_start "$tag is on GitHub"
    summary_row "On Mac #1 first" "cd ~/trinity && setup/update.sh"
    summary_row "Then the other Macs" "cd ~/trinity && setup/update.sh"
    summary_end
}

# ── Start ────────────────────────────────────────────────────────────────────

dry_run_supported=1
total_steps=5
rerun_hint="Nothing was made; running it again is safe."
start_script "release" "Release" "Makes a new version from main and puts it on GitHub." "$@"
check_what_would_be_released
choose_version
run_the_checks
make_version
push_version
finish
