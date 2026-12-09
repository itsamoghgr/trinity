import releaseNotes from "@/release-notes.json"

/** One version of Trinity, as setup/release.sh writes it into frontend/release-notes.json. */
export type Release = {
  /** "0.1.0", without the v of the git tag. */
  version: string
  /** The day it was made, "2026-12-09". */
  released_on: string
  /** What changed since the version before, one line each. */
  changes: string[]
}

/** Every version, newest first. Built into the portal, so it always matches the code that runs. */
export const RELEASES: Release[] = releaseNotes.releases

/** The version this portal is. None before the first version is made (a development build). */
export const CURRENT_RELEASE: Release | undefined = RELEASES[0]

/** "9 December 2026". */
export function formatReleaseDate(releasedOn: string): string {
  return new Date(`${releasedOn}T12:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })
}
