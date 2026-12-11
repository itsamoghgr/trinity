"use client"

import Link from "next/link"
import { CodeIcon, MessagesSquareIcon, TerminalSquareIcon, type LucideIcon } from "lucide-react"

import { CopyButton } from "@/components/shared/copy-button"
import { useMyApiKeys } from "@/features/api-keys/api-key-hooks"
import { useMyConversations } from "@/features/conversations/conversation-hooks"
import { useMyMacAccess } from "@/features/mac-accounts/mac-account-hooks"
import { useHasPermission } from "@/features/profile/profile-hooks"

function describeWhen(isoDate: string): string {
  const date = new Date(isoDate)
  return date.toDateString() === new Date().toDateString()
    ? date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
    : date.toLocaleDateString(undefined, { day: "numeric", month: "short" })
}

/** The rest of Trinity in one thin row: my latest chat, my API keys, my account on the Macs. Each only for
 * people who may use it. */
export function QuickLinksRow() {
  const canUseModels = useHasPermission("language_models.use")
  return (
    <div className="grid gap-3 md:grid-cols-3">
      {canUseModels ? <LatestChatLink /> : null}
      {canUseModels ? <ApiKeysLink /> : null}
      <MacAccessLink />
    </div>
  )
}

type QuickLinkProps = {
  href: string
  icon: LucideIcon
  title: string
  /** What is there now. Empty (undefined) while loading. */
  detail: string | undefined
  /** Something to do there without opening it, like a copy button. */
  action?: React.ReactNode
}

function QuickLink({ href, icon: Icon, title, detail, action }: QuickLinkProps) {
  return (
    <div className="flex min-w-0 items-center gap-3 rounded-2xl bg-card py-2.5 pr-2 pl-4 glass-surface">
      <Icon className="size-4 shrink-0 text-primary" aria-hidden />
      <Link
        href={href}
        className="flex min-w-0 flex-1 flex-col rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        <span className="text-sm font-medium">{title}</span>
        <span className="truncate text-xs text-muted-foreground tabular-nums">{detail ?? " "}</span>
      </Link>
      {action}
    </div>
  )
}

function LatestChatLink() {
  const { data: conversations } = useMyConversations()
  const latest = conversations?.toSorted((first, second) => second.updated_at.localeCompare(first.updated_at))[0]
  return (
    <QuickLink
      href={latest ? `/chat/${latest.id}` : "/chat"}
      icon={MessagesSquareIcon}
      title={latest ? "Carry on chatting" : "Chat"}
      detail={
        conversations === undefined
          ? undefined
          : latest
            ? `${latest.title}, ${describeWhen(latest.updated_at)}`
            : "Ask the models on the Macs anything"
      }
    />
  )
}

function ApiKeysLink() {
  const { data: apiKeys } = useMyApiKeys()
  const lastUsed = apiKeys
    ?.map((apiKey) => apiKey.last_used_at)
    .filter((lastUsedAt): lastUsedAt is string => lastUsedAt !== null)
    .toSorted()
    .at(-1)

  let detail: string | undefined
  if (apiKeys) {
    if (apiKeys.length === 0) {
      detail = "Make a key to use the models from code"
    } else {
      const count = `${apiKeys.length} ${apiKeys.length === 1 ? "key" : "keys"}`
      detail = lastUsed ? `${count}, last used ${describeWhen(lastUsed)}` : `${count}, not used yet`
    }
  }
  return <QuickLink href="/developer/api-keys" icon={CodeIcon} title="API keys" detail={detail} />
}

/** The ssh command for the Mac with the most free memory, or how far my access is. */
function MacAccessLink() {
  const { data: myAccess } = useMyMacAccess()
  const username = myAccess?.has_access ? myAccess.username : null
  const roomiestMac = (myAccess?.macs ?? [])
    .filter((mac) => mac.is_online && mac.account_state === "active")
    .toSorted((first, second) => second.free_memory_in_gigabytes - first.free_memory_in_gigabytes)[0]
  const sshCommand = username && roomiestMac ? `ssh ${username}@${roomiestMac.address}` : null

  let detail: string | undefined
  if (myAccess) {
    if (sshCommand) {
      detail = sshCommand
    } else if (username) {
      detail = `${username} is being made on the Macs`
    } else if (myAccess.latest_request?.status === "pending") {
      detail = "Your request is waiting for an admin"
    } else {
      detail = "Ask to log in to macOS itself"
    }
  }
  return (
    <QuickLink
      href="/mac-access"
      icon={TerminalSquareIcon}
      title="Mac access"
      detail={detail}
      action={
        sshCommand && roomiestMac ? (
          <CopyButton text={sshCommand} label={`ssh command for ${roomiestMac.name}`} />
        ) : undefined
      }
    />
  )
}
