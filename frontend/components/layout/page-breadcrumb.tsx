"use client"

import { Fragment } from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"

import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"

/** The readable name of each part of an address. Parts not listed here are left out of the trail,
 * except an id after one of these (see ITEM_TITLES). */
const PAGE_TITLES: Record<string, string> = {
  instances: "Instances",
  settings: "Settings",
  profile: "Profile",
  "ssh-keys": "SSH keys",
  "api-keys": "API keys",
  chat: "Chat",
  developer: "API",
  usage: "Usage",
  security: "Security",
  appearance: "Appearance",
  about: "About",
  users: "Users",
  nodes: "Macs",
  roles: "Roles",
  "access-requests": "Access requests",
  "audit-log": "Audit log",
  models: "Models",
  system: "System",
  "mac-access": "Mac access",
  "mac-accounts": "Mac accounts",
}

/** What one item is called when its id follows a list in the address, for example /instances/<id>. */
const ITEM_TITLES: Record<string, string> = {
  instances: "Instance",
  nodes: "Mac",
  chat: "Conversation",
}

type Crumb = { title: string; href: string }

function buildCrumbs(pathname: string): Crumb[] {
  const addressParts = pathname.split("/").filter(Boolean)
  if (addressParts.length === 0) {
    return [{ title: "Home", href: "/" }]
  }
  return addressParts
    .map((part, index) => ({
      title: PAGE_TITLES[part] ?? (index > 0 ? ITEM_TITLES[addressParts[index - 1]] : undefined),
      href: `/${addressParts.slice(0, index + 1).join("/")}`,
    }))
    .filter((crumb): crumb is Crumb => crumb.title !== undefined)
}

/** Where you are, for example "Settings › Profile". Earlier steps are links. */
export function PageBreadcrumb() {
  const crumbs = buildCrumbs(usePathname())

  return (
    <Breadcrumb>
      <BreadcrumbList>
        {crumbs.map((crumb, index) => {
          const isLast = index === crumbs.length - 1
          return (
            <Fragment key={crumb.href}>
              <BreadcrumbItem>
                {isLast ? (
                  <BreadcrumbPage>{crumb.title}</BreadcrumbPage>
                ) : (
                  <BreadcrumbLink asChild>
                    <Link href={crumb.href}>{crumb.title}</Link>
                  </BreadcrumbLink>
                )}
              </BreadcrumbItem>
              {isLast ? null : <BreadcrumbSeparator />}
            </Fragment>
          )
        })}
      </BreadcrumbList>
    </Breadcrumb>
  )
}
