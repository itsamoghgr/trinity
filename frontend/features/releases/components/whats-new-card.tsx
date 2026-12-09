import { ChevronRightIcon } from "lucide-react"

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

import { CURRENT_RELEASE, formatReleaseDate, RELEASES, type Release } from "../release-types"

function ChangeList({ release }: { release: Release }) {
  return (
    <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm leading-relaxed marker:text-primary">
      {release.changes.map((change) => (
        <li key={change}>{change}</li>
      ))}
    </ul>
  )
}

/** The changes in this version, with the earlier versions folded underneath. */
export function WhatsNewCard() {
  if (!CURRENT_RELEASE) {
    return null
  }
  const earlierReleases = RELEASES.slice(1)

  return (
    <Card>
      <CardHeader>
        <CardTitle>What&apos;s new in {CURRENT_RELEASE.version}</CardTitle>
        <CardDescription>Everything that changed since the version before.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <ChangeList release={CURRENT_RELEASE} />
        {earlierReleases.length > 0 ? (
          <div className="flex flex-col gap-1 border-t pt-4">
            <p className="text-sm font-medium text-muted-foreground">Earlier versions</p>
            {earlierReleases.map((release) => (
              <details key={release.version} className="group rounded-2xl px-1">
                <summary className="flex cursor-pointer list-none items-center gap-2 rounded-xl py-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
                  <ChevronRightIcon className="size-4 text-muted-foreground transition-transform duration-300 ease-spring group-open:rotate-90" />
                  {release.version}
                  <span className="font-normal text-muted-foreground">{formatReleaseDate(release.released_on)}</span>
                </summary>
                <div className="pt-1 pb-3 pl-6">
                  <ChangeList release={release} />
                </div>
              </details>
            ))}
          </div>
        ) : null}
      </CardContent>
    </Card>
  )
}
