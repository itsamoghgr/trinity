"use client"

import { useState } from "react"
import { CircleAlertIcon, EllipsisIcon, LogOutIcon, PlayIcon, Share2Icon, SquareIcon, Trash2Icon, UsersIcon } from "lucide-react"
import { toast } from "sonner"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { TableCell, TableRow } from "@/components/ui/table"
import { useHasPermission, useMyProfile } from "@/features/profile/profile-hooks"

import { useStartInstance, useStopInstance, useUnshareInstance } from "../instance-hooks"
import type { Instance } from "../instance-types"
import { DeleteInstanceDialog } from "./delete-instance-dialog"
import { describeCreationStep, InstanceProgress } from "./instance-progress"
import { InstanceStatusBadge } from "./instance-status-badge"
import { ShareInstanceDialog } from "./share-instance-dialog"

const MILLISECONDS_IN_A_DAY = 24 * 60 * 60 * 1000

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  size: "hidden md:table-cell",
  expires: "hidden lg:table-cell",
  node: "hidden xl:table-cell",
  owner: "hidden sm:table-cell",
}

function hasExpired(expiresAt: string | null): boolean {
  return expiresAt !== null && new Date(expiresAt).getTime() <= Date.now()
}

function describeExpiry(expiresAt: string | null): string {
  if (expiresAt === null) {
    return "Never"
  }
  const daysLeft = Math.ceil((new Date(expiresAt).getTime() - Date.now()) / MILLISECONDS_IN_A_DAY)
  if (daysLeft <= 0) {
    return "Expired"
  }
  return new Intl.RelativeTimeFormat(undefined, { numeric: "auto" }).format(daysLeft, "day")
}

type InstanceRowProps = {
  instance: Instance
  /** When listing everyone's instances: who owns this one. Leave out to hide the Owner column. */
  ownerName?: string
}

export function InstanceRow({ instance, ownerName }: InstanceRowProps) {
  const { data: myProfile } = useMyProfile()
  const canManageAllInstances = useHasPermission("instances.manage_all")
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const [isShareOpen, setIsShareOpen] = useState(false)
  const startInstance = useStartInstance()
  const stopInstance = useStopInstance()
  const unshareInstance = useUnshareInstance()

  const showsOwner = ownerName !== undefined
  // The backend allows changing an instance to its owner, or to anyone with instances.manage_all.
  const mayChange = instance.owner_user_id === myProfile?.id || canManageAllInstances
  // The backend refuses to start an expired instance; it is deleted after the grace period.
  // Only a stopped instance can be started: the backend refuses the rest (a failed one is deleted instead).
  const canStart = mayChange && !hasExpired(instance.expires_at) && instance.status === "stopped"
  const canStop = mayChange && instance.status === "running"
  const canDelete = mayChange && instance.status !== "deleting" && instance.status !== "deleted"
  const canShare = mayChange && instance.status !== "deleting" && instance.status !== "deleted"
  const showsFailure = instance.status === "failed" && instance.failure_message !== null

  function leaveSharedInstance() {
    if (!myProfile) {
      return
    }
    unshareInstance.mutate(
      { instanceId: instance.id, userId: myProfile.id },
      {
        onSuccess: () => toast.success(`You no longer have access to "${instance.name}".`),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  function runAction(action: typeof startInstance, doneMessage: string) {
    action.mutate(instance.id, {
      onSuccess: () => toast.success(doneMessage),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <>
      <TableRow className={showsFailure ? "border-b-0" : undefined}>
        <TableCell className="pl-4">
          <span className="font-mono font-medium">{instance.name}</span>
          {instance.is_shared_with_me ? (
            <span className="block text-xs text-muted-foreground">Shared by {instance.owner_full_name}</span>
          ) : instance.shared_with_count > 0 ? (
            <span className="flex items-center gap-1 text-xs text-muted-foreground">
              <UsersIcon className="size-3" /> Shared with {instance.shared_with_count}
            </span>
          ) : null}
        </TableCell>
        {showsOwner ? (
          <TableCell className={`${COLUMN_VISIBILITY.owner} text-muted-foreground`}>{ownerName}</TableCell>
        ) : null}
        <TableCell>
          <InstanceStatusBadge status={instance.status} />
          <InstanceProgress instance={instance} />
        </TableCell>
        <TableCell className={`${COLUMN_VISIBILITY.size} text-muted-foreground tabular-nums`}>
          {instance.cpu_cores} CPU · {instance.memory_in_gigabytes} GB · {instance.disk_in_gigabytes} GB
          <span className="block text-xs">{instance.image_name}</span>
        </TableCell>
        <TableCell className={`${COLUMN_VISIBILITY.node} text-muted-foreground`}>
          {instance.node_name ?? "—"}
        </TableCell>
        <TableCell className={`${COLUMN_VISIBILITY.expires} text-muted-foreground`}>
          {describeExpiry(instance.expires_at)}
        </TableCell>
        <TableCell>
          {instance.status === "running" && instance.ssh_command ? (
            <div className="flex w-fit max-w-[26rem] items-center gap-1 rounded-lg bg-muted/60 py-0.5 pr-0.5 pl-3">
              <code className="min-w-0 truncate font-mono text-xs" title={instance.ssh_command}>
                {instance.ssh_command}
              </code>
              <CopyButton text={instance.ssh_command} label="ssh command" />
            </div>
          ) : (
            <span className="text-muted-foreground">—</span>
          )}
        </TableCell>
        <TableCell className="w-10 pr-4 text-right">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${instance.name}`}>
                <EllipsisIcon />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {instance.is_shared_with_me && !mayChange ? (
                <DropdownMenuItem disabled={unshareInstance.isPending} onClick={leaveSharedInstance}>
                  <LogOutIcon /> Remove my access
                </DropdownMenuItem>
              ) : (
                <DropdownMenuItem disabled={!canShare} onClick={() => setIsShareOpen(true)}>
                  <Share2Icon /> Share
                </DropdownMenuItem>
              )}
              <DropdownMenuSeparator />
              <DropdownMenuItem
                disabled={!canStart}
                onClick={() => runAction(startInstance, `Starting "${instance.name}".`)}
              >
                <PlayIcon /> Start
              </DropdownMenuItem>
              <DropdownMenuItem
                disabled={!canStop}
                onClick={() => runAction(stopInstance, `Stopping "${instance.name}".`)}
              >
                <SquareIcon /> Stop
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" disabled={!canDelete} onClick={() => setIsDeleteOpen(true)}>
                <Trash2Icon /> Delete
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
          <DeleteInstanceDialog instance={instance} open={isDeleteOpen} onOpenChange={setIsDeleteOpen} />
          {canShare ? <ShareInstanceDialog instance={instance} open={isShareOpen} onOpenChange={setIsShareOpen} /> : null}
        </TableCell>
      </TableRow>
      {showsFailure ? (
        <TableRow className="hover:bg-transparent">
          <TableCell colSpan={showsOwner ? 8 : 7} className="pt-0">
            <div className="flex items-start gap-2 text-xs text-destructive">
              <CircleAlertIcon className="mt-px size-3.5 shrink-0" />
              <span className="whitespace-normal">
                {instance.creation_step ? (
                  <span className="font-medium">Stopped at {describeCreationStep(instance.creation_step)}. </span>
                ) : null}
                {instance.failure_message}
              </span>
            </div>
          </TableCell>
        </TableRow>
      ) : null}
    </>
  )
}
