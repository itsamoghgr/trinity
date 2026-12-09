"use client"

import { useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { CircleAlertIcon, EllipsisIcon, LogOutIcon, PlayIcon, Share2Icon, SquareIcon, Trash2Icon, UsersIcon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { TableCell, TableRow } from "@/components/ui/table"
import { useMyProfile } from "@/features/profile/profile-hooks"

import {
  describeExpiry,
  useInstancePermissions,
  useStartInstance,
  useStopInstance,
  useUnshareInstance,
} from "../instance-hooks"
import type { Instance } from "../instance-types"
import { ConnectInstanceDialog } from "./connect-instance-dialog"
import { DeleteInstanceDialog } from "./delete-instance-dialog"
import { describeCreationStep, InstanceProgress } from "./instance-progress"
import { InstanceStatusBadge } from "./instance-status-badge"
import { ShareInstanceDialog } from "./share-instance-dialog"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  size: "hidden md:table-cell",
  expires: "hidden lg:table-cell",
  node: "hidden xl:table-cell",
  owner: "hidden sm:table-cell",
}

type InstanceRowProps = {
  instance: Instance
  /** When listing everyone's instances: who owns this one. Leave out to hide the Owner column. */
  ownerName?: string
}

export function InstanceRow({ instance, ownerName }: InstanceRowProps) {
  const router = useRouter()
  const { data: myProfile } = useMyProfile()
  const { canStart, canStop, canDelete, canShare, canOnlyLeave } = useInstancePermissions(instance)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const [isShareOpen, setIsShareOpen] = useState(false)
  const startInstance = useStartInstance()
  const stopInstance = useStopInstance()
  const unshareInstance = useUnshareInstance()

  const showsOwner = ownerName !== undefined
  const instancePageAddress = `/instances/${instance.id}`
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

  /** A click anywhere on the row opens the instance's page, except on its buttons, links and menus.
   * Dialogs opened from the row are drawn elsewhere on the page, but their clicks still reach the row: ignore them. */
  function openInstancePage(event: React.MouseEvent<HTMLTableRowElement>) {
    const clickedElement = event.target as HTMLElement
    if (!event.currentTarget.contains(clickedElement) || clickedElement.closest("button, a, [role='menuitem']")) {
      return
    }
    router.push(instancePageAddress)
  }

  function runAction(action: typeof startInstance, doneMessage: string) {
    action.mutate(instance.id, {
      onSuccess: () => toast.success(doneMessage),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <>
      <TableRow
        className={`cursor-pointer ${showsFailure ? "border-b-0" : ""}`}
        onClick={openInstancePage}
      >
        <TableCell className="pl-4">
          <Link
            href={instancePageAddress}
            className="font-mono font-medium break-all underline-offset-4 hover:underline"
          >
            {instance.name}
          </Link>
          {/* The Size column is hidden on small screens, so the size shows under the name there. */}
          <span className="block text-xs text-muted-foreground tabular-nums md:hidden">
            {instance.cpu_cores} CPU · {instance.memory_in_gigabytes} GB
          </span>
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
            <ConnectInstanceDialog instance={instance} />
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
              {canOnlyLeave ? (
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
        <TableRow className="cursor-pointer hover:bg-transparent" onClick={openInstancePage}>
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
