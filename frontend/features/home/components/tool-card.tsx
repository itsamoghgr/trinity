import Link from "next/link"
import { ArrowRightIcon, type LucideIcon } from "lucide-react"

import { Skeleton } from "@/components/ui/skeleton"

type ToolCardProps = {
  title: string
  href: string
  icon: LucideIcon
  /** One line of what is going on there now. Empty (undefined) while loading. */
  summary: string | undefined
  /** What is there now: a short list, a command, or the first thing to do. */
  children?: React.ReactNode
}

/** A card on the home page for one part of Trinity: what is going on there now, and the way in.
 * It fills the height it is given, so a row of them lines up whatever each one holds. */
export function ToolCard({ title, href, icon: Icon, summary, children }: ToolCardProps) {
  return (
    <section className="flex h-full min-w-0 flex-col gap-3 rounded-xl border bg-card p-4 text-card-foreground shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <Link
          href={href}
          className="flex items-center gap-2 rounded-sm text-sm font-medium underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <Icon className="size-4 text-primary" />
          {title}
        </Link>
        <Link
          href={href}
          aria-label={`Open ${title}`}
          className="rounded-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <ArrowRightIcon className="size-4" />
        </Link>
      </div>
      {summary === undefined ? (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-4 w-1/2" />
        </div>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">{summary}</p>
          {children ? <div className="flex min-w-0 flex-1 flex-col justify-end gap-2">{children}</div> : null}
        </>
      )}
    </section>
  )
}
