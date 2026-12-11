"use client"

import { CircleAlertIcon, CircleCheckIcon, LockIcon } from "lucide-react"

import { describeModelDetails, describeSize, describeToolSupport } from "../language-model-hooks"
import type { LanguageModelCheck } from "../language-model-types"

/** What the check found: why a model cannot be added, or what it is and how much memory it needs. */
export function LanguageModelCheckResult({ check }: { check: LanguageModelCheck }) {
  if (!check.can_be_added) {
    return (
      <div role="alert" className="flex flex-col gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3">
        <p className="flex items-center gap-2 text-sm font-medium text-destructive">
          <CircleAlertIcon className="size-4" />
          {check.hugging_face_repository} cannot be added
        </p>
        <ul className="flex list-disc flex-col gap-1 pl-6 text-sm text-muted-foreground">
          {check.problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-muted/30 p-3">
      <p className="flex items-center gap-2 text-sm font-medium">
        <CircleCheckIcon className="size-4 text-primary" />
        Ready to add: {check.hugging_face_repository}
      </p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        <dt className="text-muted-foreground">Download</dt>
        <dd>{check.weights_size_in_bytes ? describeSize(check.weights_size_in_bytes) : "Unknown"}</dd>
        <dt className="text-muted-foreground">Memory</dt>
        <dd>
          About {check.estimated_memory_in_gigabytes} GB
          {check.fits_on_one_mac === false ? " (more than one Mac has: it will run across several)" : null}
        </dd>
        <dt className="text-muted-foreground">Model</dt>
        <dd>{describeModelDetails(check)}</dd>
        <dt className="text-muted-foreground">License</dt>
        <dd className="flex items-center gap-1.5">
          {check.license ?? "Not stated"}
          {check.is_gated ? (
            <span className="flex items-center gap-1 text-muted-foreground">
              <LockIcon className="size-3.5" /> gated
            </span>
          ) : null}
        </dd>
        <dt className="text-muted-foreground">Tools</dt>
        <dd>{describeToolSupport(check.supports_tools)}</dd>
        <dt className="text-muted-foreground">Revision</dt>
        <dd className="truncate font-mono text-xs leading-5" title={check.revision ?? undefined}>
          {check.revision?.slice(0, 12)}
        </dd>
      </dl>
    </div>
  )
}
