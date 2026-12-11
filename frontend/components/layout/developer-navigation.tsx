"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { ActivityIcon, KeySquareIcon, RocketIcon, type LucideIcon } from "lucide-react"

import { useMyProfile } from "@/features/profile/profile-hooks"
import type { PermissionKey } from "@/features/profile/profile-types"
import { cn } from "@/lib/utils"

/** A tab is shown to people with at least one of its permissions. */
type DeveloperTab = { title: string; href: string; icon: LucideIcon; anyOfPermissionKeys: PermissionKey[] }

const DEVELOPER_TABS: DeveloperTab[] = [
  { title: "Get started", href: "/developer", icon: RocketIcon, anyOfPermissionKeys: ["language_models.use"] },
  { title: "API keys", href: "/developer/api-keys", icon: KeySquareIcon, anyOfPermissionKeys: ["language_models.use"] },
  {
    title: "Usage",
    href: "/developer/usage",
    icon: ActivityIcon,
    anyOfPermissionKeys: ["language_models.use", "language_models.manage"],
  },
]

/** The API section's tabs: a column on wide screens, a scrollable row on small ones (as in Settings). */
export function DeveloperNavigation() {
  const pathname = usePathname()
  const { data: myProfile } = useMyProfile()
  const visibleTabs = DEVELOPER_TABS.filter((tab) =>
    tab.anyOfPermissionKeys.some((permissionKey) => myProfile?.permission_keys.includes(permissionKey) ?? false)
  )

  return (
    <nav aria-label="API" className="flex gap-1 overflow-x-auto lg:w-48 lg:shrink-0 lg:flex-col">
      {visibleTabs.map((tab) => {
        const isCurrent = pathname === tab.href
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={isCurrent ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
              isCurrent && "bg-muted text-foreground"
            )}
          >
            <tab.icon className="size-4" />
            {tab.title}
          </Link>
        )
      })}
    </nav>
  )
}
