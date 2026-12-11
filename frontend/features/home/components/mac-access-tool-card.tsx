"use client"

import Link from "next/link"
import { TerminalSquareIcon } from "lucide-react"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import { useMyMacAccess } from "@/features/mac-accounts/mac-account-hooks"

import { ToolCard } from "./tool-card"

/** My account on the Macs themselves: the ssh command for the Mac with the most free memory, or how to get one. */
export function MacAccessToolCard() {
  const { data: myAccess } = useMyMacAccess()
  const username = myAccess?.has_access ? myAccess.username : null
  const readyMacs = myAccess?.macs.filter((mac) => mac.is_online && mac.account_state === "active") ?? []
  const roomiestMac = readyMacs.toSorted(
    (first, second) => second.free_memory_in_gigabytes - first.free_memory_in_gigabytes
  )[0]

  let summary: string | undefined
  if (myAccess) {
    if (username && roomiestMac) {
      summary = `${roomiestMac.name} has the most memory free: ${roomiestMac.free_memory_in_gigabytes} GB.`
    } else if (username) {
      summary = `Your account ${username} is being made on the Macs.`
    } else if (myAccess.latest_request?.status === "pending") {
      summary = "Your request to log in to the Macs is waiting for an admin."
    } else {
      summary = "Log in to macOS itself, for the GPU, Metal and MLX."
    }
  }

  return (
    <ToolCard title="Mac access" href="/mac-access" icon={TerminalSquareIcon} summary={summary}>
      {username && roomiestMac ? (
        <div className="flex items-center gap-1 rounded-lg bg-muted/50 py-1 pr-1 pl-3">
          <code className="min-w-0 flex-1 truncate font-mono text-xs">
            ssh {username}@{roomiestMac.address}
          </code>
          <CopyButton text={`ssh ${username}@${roomiestMac.address}`} label={`ssh command for ${roomiestMac.name}`} />
        </div>
      ) : myAccess && !username && myAccess.latest_request?.status !== "pending" ? (
        <Button asChild size="sm" variant="outline" className="self-start">
          <Link href="/mac-access">Ask for access</Link>
        </Button>
      ) : null}
    </ToolCard>
  )
}
