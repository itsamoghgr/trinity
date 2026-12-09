"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { InfoIcon, KeyRoundIcon, PaletteIcon, ShieldIcon, UserIcon, type LucideIcon } from "lucide-react"

import { cn } from "@/lib/utils"

type SettingsTab = { title: string; href: string; icon: LucideIcon }

const SETTINGS_TABS: SettingsTab[] = [
  { title: "Profile", href: "/settings/profile", icon: UserIcon },
  { title: "SSH keys", href: "/settings/ssh-keys", icon: KeyRoundIcon },
  { title: "Security", href: "/settings/security", icon: ShieldIcon },
  { title: "Appearance", href: "/settings/appearance", icon: PaletteIcon },
  { title: "About", href: "/settings/about", icon: InfoIcon },
]

/** The settings tabs: a column on wide screens, a scrollable row on small ones. */
export function SettingsNavigation() {
  const pathname = usePathname()

  return (
    <nav aria-label="Settings" className="flex gap-1 overflow-x-auto lg:w-48 lg:shrink-0 lg:flex-col">
      {SETTINGS_TABS.map((tab) => {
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
