"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import {
  HouseIcon,
  InboxIcon,
  MonitorIcon,
  ScrollTextIcon,
  ServerIcon,
  SettingsIcon,
  ShieldCheckIcon,
  UsersIcon,
  type LucideIcon,
} from "lucide-react"

import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
} from "@/components/ui/sidebar"
import { usePendingAccessRequestCount } from "@/features/access-requests/access-request-hooks"
import { useMyProfile } from "@/features/profile/profile-hooks"
import type { PermissionKey } from "@/features/profile/profile-types"
import { UserMenu } from "@/features/session/components/user-menu"

type NavigationItem = { title: string; href: string; icon: LucideIcon; badgeCount?: number }
type AdminNavigationItem = NavigationItem & { permissionKey: PermissionKey }

const NAVIGATION_ITEMS: NavigationItem[] = [
  { title: "Home", href: "/", icon: HouseIcon },
  { title: "Instances", href: "/instances", icon: ServerIcon },
  { title: "Settings", href: "/settings", icon: SettingsIcon },
]

/** Shown only to people with the permission; the Admin group is hidden when none are left. */
const ADMIN_NAVIGATION_ITEMS: AdminNavigationItem[] = [
  { title: "Access requests", href: "/admin/access-requests", icon: InboxIcon, permissionKey: "access_requests.review" },
  { title: "Users", href: "/admin/users", icon: UsersIcon, permissionKey: "users.view" },
  { title: "Roles", href: "/admin/roles", icon: ShieldCheckIcon, permissionKey: "roles.manage" },
  { title: "Macs", href: "/admin/nodes", icon: MonitorIcon, permissionKey: "nodes.view" },
  { title: "Audit log", href: "/admin/audit-log", icon: ScrollTextIcon, permissionKey: "audit_logs.view" },
]

function isCurrentPage(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`)
}

function NavigationLinks({ items, pathname }: { items: NavigationItem[]; pathname: string }) {
  return (
    <SidebarMenu>
      {items.map((item) => (
        <SidebarMenuItem key={item.href}>
          <SidebarMenuButton asChild isActive={isCurrentPage(pathname, item.href)} tooltip={item.title}>
            <Link href={item.href}>
              <item.icon />
              <span>{item.title}</span>
            </Link>
          </SidebarMenuButton>
          {item.badgeCount ? <SidebarMenuBadge>{item.badgeCount}</SidebarMenuBadge> : null}
        </SidebarMenuItem>
      ))}
    </SidebarMenu>
  )
}

export function AppSidebar() {
  const pathname = usePathname()
  const { data: myProfile } = useMyProfile()
  const pendingAccessRequestCount = usePendingAccessRequestCount()
  const allowedAdminItems = ADMIN_NAVIGATION_ITEMS.filter((item) =>
    myProfile?.permission_keys.includes(item.permissionKey)
  ).map((item) =>
    item.href === "/admin/access-requests" ? { ...item, badgeCount: pendingAccessRequestCount } : item
  )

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
            <NavigationLinks items={NAVIGATION_ITEMS} pathname={pathname} />
          </SidebarGroupContent>
        </SidebarGroup>
        {allowedAdminItems.length > 0 ? (
          <SidebarGroup>
            <SidebarGroupLabel>Admin</SidebarGroupLabel>
            <SidebarGroupContent>
              <NavigationLinks items={allowedAdminItems} pathname={pathname} />
            </SidebarGroupContent>
          </SidebarGroup>
        ) : null}
      </SidebarContent>
      <SidebarFooter>
        <UserMenu />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
