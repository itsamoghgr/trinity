"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import {
  BrainCircuitIcon,
  CodeIcon,
  HouseIcon,
  InboxIcon,
  MessagesSquareIcon,
  MonitorIcon,
  ScrollTextIcon,
  ServerIcon,
  SettingsIcon,
  ShieldCheckIcon,
  TerminalSquareIcon,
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
import { usePendingMacAccessRequestCount } from "@/features/mac-accounts/mac-account-hooks"
import { useMyProfile } from "@/features/profile/profile-hooks"
import type { PermissionKey } from "@/features/profile/profile-types"
import { UserMenu } from "@/features/session/components/user-menu"

import { TrinityDots, TrinityWordmark } from "./trinity-logo"

type NavigationItem = { title: string; href: string; icon: LucideIcon; badgeCount?: number }
type AdminNavigationItem = NavigationItem & { permissionKey: PermissionKey }
/** anyOfPermissionKeys: shown only to people with at least one of them. */
type MainNavigationItem = NavigationItem & { anyOfPermissionKeys?: PermissionKey[] }

const NAVIGATION_ITEMS: MainNavigationItem[] = [
  { title: "Home", href: "/", icon: HouseIcon },
  { title: "Instances", href: "/instances", icon: ServerIcon },
  {
    title: "Chat",
    href: "/chat",
    icon: MessagesSquareIcon,
    anyOfPermissionKeys: ["language_models.use"],
  },
  {
    title: "Models",
    href: "/models",
    icon: BrainCircuitIcon,
    anyOfPermissionKeys: ["language_models.use", "language_models.add", "language_models.manage"],
  },
  {
    title: "API",
    href: "/developer",
    icon: CodeIcon,
    anyOfPermissionKeys: ["language_models.use", "language_models.manage"],
  },
  // Everyone: people without access ask for it there.
  { title: "Mac access", href: "/mac-access", icon: TerminalSquareIcon },
  { title: "Settings", href: "/settings", icon: SettingsIcon },
]

/** Shown only to people with the permission; the Admin group is hidden when none are left. */
const ADMIN_NAVIGATION_ITEMS: AdminNavigationItem[] = [
  { title: "Access requests", href: "/admin/access-requests", icon: InboxIcon, permissionKey: "access_requests.review" },
  { title: "Users", href: "/admin/users", icon: UsersIcon, permissionKey: "users.view" },
  { title: "Roles", href: "/admin/roles", icon: ShieldCheckIcon, permissionKey: "roles.manage" },
  { title: "Macs", href: "/admin/nodes", icon: MonitorIcon, permissionKey: "nodes.view" },
  {
    title: "Mac accounts",
    href: "/admin/mac-accounts",
    icon: TerminalSquareIcon,
    permissionKey: "mac_accounts.manage",
  },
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
  const pendingMacAccessRequestCount = usePendingMacAccessRequestCount()
  const badgeCounts: Record<string, number> = {
    "/admin/access-requests": pendingAccessRequestCount,
    "/admin/mac-accounts": pendingMacAccessRequestCount,
  }
  const allowedMainItems = NAVIGATION_ITEMS.filter(
    (item) =>
      item.anyOfPermissionKeys === undefined ||
      item.anyOfPermissionKeys.some((permissionKey) => myProfile?.permission_keys.includes(permissionKey))
  )
  const allowedAdminItems = ADMIN_NAVIGATION_ITEMS.filter((item) =>
    myProfile?.permission_keys.includes(item.permissionKey)
  ).map((item) => (badgeCounts[item.href] ? { ...item, badgeCount: badgeCounts[item.href] } : item))

  return (
    <Sidebar variant="floating" collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" asChild>
              <Link href="/" aria-label="Trinity home">
                <TrinityWordmark className="flex-1 text-center text-[15px] text-sidebar-primary group-data-[collapsible=icon]:hidden" />
                {/* When the side bar is folded to icons, the three dots stand for the name. */}
                <span className="hidden w-full justify-center group-data-[collapsible=icon]:flex">
                  <TrinityDots />
                </span>
              </Link>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <NavigationLinks items={allowedMainItems} pathname={pathname} />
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
