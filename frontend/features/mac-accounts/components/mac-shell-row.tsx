import { CopyButton } from "@/components/shared/copy-button"
import { cn } from "@/lib/utils"

import type { MacForShell } from "../mac-account-types"

type MacShellRowProps = {
  mac: MacForShell
  username: string
}

/** One Mac: the ssh command to log in to it, how much memory is free there, and whether the account is ready. */
export function MacShellRow({ mac, username }: MacShellRowProps) {
  const sshCommand = `ssh ${username}@${mac.address}`
  const isReady = mac.account_state === "active"

  return (
    <li className="flex flex-col gap-3 px-6 py-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="flex items-center gap-2 font-medium">
          <span
            aria-hidden
            className={cn("size-2 rounded-full", mac.is_online ? "bg-running" : "bg-muted-foreground/40")}
          />
          {mac.name}
          {!mac.is_online ? <span className="font-normal text-muted-foreground">offline</span> : null}
        </span>
        <span className="text-sm text-muted-foreground tabular-nums">
          <span className="font-medium text-foreground">{mac.free_memory_in_gigabytes} GB</span> memory free of{" "}
          {mac.total_memory_in_gigabytes} GB
        </span>
      </div>
      <div className={cn("flex items-center gap-1 rounded-lg bg-muted/60 py-1 pr-1 pl-3", !isReady && "opacity-60")}>
        <code className="min-w-0 flex-1 py-1.5 font-mono text-sm break-all">{sshCommand}</code>
        <CopyButton text={sshCommand} label={`ssh command for ${mac.name}`} />
      </div>
      {mac.account_state === "missing" ? (
        <p className="text-xs text-destructive">
          Your account could not be made on this Mac: {mac.problem} An admin can sort it out.
        </p>
      ) : mac.account_state === null ? (
        <p className="text-xs text-muted-foreground">
          {mac.is_online
            ? "Your account is being made on this Mac. It is ready within a minute."
            : "Your account is made on this Mac when it is back online."}
        </p>
      ) : mac.account_state === "locked" ? (
        <p className="text-xs text-muted-foreground">Your account is being unlocked on this Mac.</p>
      ) : null}
    </li>
  )
}
