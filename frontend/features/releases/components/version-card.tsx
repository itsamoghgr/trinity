import { TrinityDots } from "@/components/layout/trinity-logo"
import { Card, CardContent } from "@/components/ui/card"

import { CURRENT_RELEASE, formatReleaseDate } from "../release-types"

/** Which version of Trinity this is, and when it was made. */
export function VersionCard() {
  return (
    <Card>
      <CardContent className="flex items-center gap-5">
        <TrinityDots size="large" />
        <div className="flex flex-col gap-1">
          <p className="text-2xl font-bold tracking-[-0.02em]">
            {CURRENT_RELEASE ? `Trinity ${CURRENT_RELEASE.version}` : "Trinity, development version"}
          </p>
          <p className="text-sm text-muted-foreground">
            {CURRENT_RELEASE
              ? `Released ${formatReleaseDate(CURRENT_RELEASE.released_on)}`
              : "Not a released version: it runs the newest code, before setup/release.sh numbered it."}
          </p>
        </div>
      </CardContent>
    </Card>
  )
}
