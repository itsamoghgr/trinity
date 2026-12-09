"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { HouseIcon, ServerIcon, SettingsIcon, type LucideIcon } from "lucide-react"

import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
} from "@/components/ui/sidebar"
import { UserMenu } from "@/features/session/components/user-menu"

type NavigationItem = { title: string; href: string; icon: LucideIcon }

const NAVIGATION_ITEMS: NavigationItem[] = [
  { title: "Home", href: "/", icon: HouseIcon },
  { title: "Instances", href: "/instances", icon: ServerIcon },
  { title: "Settings", href: "/settings", icon: SettingsIcon },
]

function isCurrentPage(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`)
}

export function AppSidebar() {
  const pathname = usePathname()

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" asChild>
              <Link href="/">
                {/* Spaced out with CSS, so screen readers still read the word "Trinity". */}
                <span className="flex-1 pl-[0.35em] text-center font-semibold tracking-[0.35em] text-sidebar-primary uppercase group-data-[collapsible=icon]:hidden">
                  Trinity
                </span>
                {/* When the sidebar is folded to icons, only the first letter fits. */}
                <span aria-hidden className="hidden w-full text-center font-semibold text-sidebar-primary group-data-[collapsible=icon]:block">
                  T
                </span>
              </Link>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <SidebarMenu>
              {NAVIGATION_ITEMS.map((item) => (
                <SidebarMenuItem key={item.href}>
                  <SidebarMenuButton asChild isActive={isCurrentPage(pathname, item.href)} tooltip={item.title}>
                    <Link href={item.href}>
                      <item.icon />
                      <span>{item.title}</span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter>
        <UserMenu />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
