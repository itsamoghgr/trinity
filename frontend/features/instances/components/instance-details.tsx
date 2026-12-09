"use client"

import { useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import {
  ArrowLeftIcon,
  CircleAlertIcon,
  KeyRoundIcon,
  LogOutIcon,
  PlayIcon,
  SearchXIcon,
  Share2Icon,
  SquareIcon,
  Trash2Icon,
  TriangleAlertIcon,
  UsersIcon,
} from "lucide-react"
import { toast } from "sonner"

import { CopyButton } from "@/components/shared/copy-button"
import { EmptyState } from "@/components/shared/empty-state"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useMyProfile } from "@/features/profile/profile-hooks"
import { useMySshKeys } from "@/features/ssh-keys/ssh-key-hooks"

import {
  describeExpiry,
  isInstanceNotFound,
  useChangeInstanceSshKeys,
  useInstance,
  useInstancePermissions,
  useInstanceShares,
  useStartInstance,
  useStopInstance,
  useUnshareInstance,
} from "../instance-hooks"
import type { Instance } from "../instance-types"
import { describeHowInstanceIsReached, InstanceConnectionDetails } from "./instance-connection-details"
import { DeleteInstanceDialog } from "./delete-instance-dialog"
import { InstanceNetworkCard } from "./instance-network-card"
import { describeCreationStep, InstanceProgress } from "./instance-progress"
import { InstanceSshKeyPicker } from "./instance-ssh-key-picker"
import { InstanceStatusBadge } from "./instance-status-badge"
import { ShareInstanceDialog } from "./share-instance-dialog"

function formatDateTime(timestamp: string | null): string {
  return timestamp === null
    ? "—"
    : new Date(timestamp).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
}

/**
 * Everything about one instance on its own page: status and actions, how to connect, which ports others
 * can reach, its details, which SSH keys may log in, and who it is shared with. Refreshes by itself while it is changing.
 */
export function InstanceDetails({ instanceId }: { instanceId: string }) {
  const { data: instance, isPending, error } = useInstance(instanceId)

  if (isPending) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-16 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    )
  }
  if (isInstanceNotFound(error)) {
    return (
      <EmptyState
        icon={SearchXIcon}
        title="Instance not found"
        description="It was deleted, or it is not yours or shared with you."
        action={
          <Button asChild variant="outline">
            <Link href="/instances">
              <ArrowLeftIcon /> All instances
            </Link>
          </Button>
        }
      />
    )
  }
  if (error || !instance) {
    return <p className="text-sm text-destructive">{error?.message ?? "Could not load the instance."}</p>
  }

  return (
    <>
      <InstanceHeader instance={instance} />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex min-w-0 flex-col gap-6">
          <ConnectCard instance={instance} />
          <InstanceNetworkCard instance={instance} />
          <SshKeysCard instance={instance} />
        </div>
        <div className="flex min-w-0 flex-col gap-6">
          <AboutCard instance={instance} />
          <SharingCard instance={instance} />
        </div>
      </div>
    </>
  )
}

/** Name, status, progress or failure, and the actions. */
function InstanceHeader({ instance }: { instance: Instance }) {
  const router = useRouter()
  const { data: myProfile } = useMyProfile()
  const { canStart, canStop, canDelete, canOnlyLeave } = useInstancePermissions(instance)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const startInstance = useStartInstance()
  const stopInstance = useStopInstance()
  const unshareInstance = useUnshareInstance()

  function runAction(action: typeof startInstance, doneMessage: string) {
    action.mutate(instance.id, {
      onSuccess: () => toast.success(doneMessage),
      onError: (error) => toast.error(error.message),
    })
  }

  function leave() {
    if (!myProfile) {
      return
    }
    unshareInstance.mutate(
      { instanceId: instance.id, userId: myProfile.id },
      {
        onSuccess: () => {
          toast.success(`You no longer have access to "${instance.name}".`)
          router.push("/instances")
        },
        onError: (error) => toast.error(error.message),
      }
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start gap-4">
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-[34px] leading-tight font-bold tracking-[-0.025em] break-all">{instance.name}</h1>
            <InstanceStatusBadge status={instance.status} />
          </div>
          <p className="text-sm text-muted-foreground">
            {instance.image_name} · {instance.cpu_cores} CPU · {instance.memory_in_gigabytes} GB memory ·{" "}
            {instance.disk_in_gigabytes} GB disk
            {instance.is_shared_with_me ? ` · Shared by ${instance.owner_full_name}` : ""}
          </p>
          <InstanceProgress instance={instance} isFullWidth />
        </div>
        <div className="flex flex-wrap gap-2">
          {canOnlyLeave ? (
            <Button variant="outline" disabled={unshareInstance.isPending} onClick={leave}>
              <LogOutIcon /> Remove my access
            </Button>
          ) : (
            <>
              {instance.status === "stopped" ? (
                <Button
                  disabled={!canStart || startInstance.isPending}
                  onClick={() => runAction(startInstance, `Starting "${instance.name}".`)}
                >
                  <PlayIcon /> Start
                </Button>
              ) : (
                <Button
                  variant="outline"
                  disabled={!canStop || stopInstance.isPending}
                  onClick={() => runAction(stopInstance, `Stopping "${instance.name}".`)}
                >
                  <SquareIcon /> Stop
                </Button>
              )}
              <Button variant="outline" disabled={!canDelete} onClick={() => setIsDeleteOpen(true)}>
                <Trash2Icon /> Delete
              </Button>
            </>
          )}
        </div>
      </div>
      {instance.status === "failed" && instance.failure_message !== null ? (
        <div className="flex items-start gap-2 rounded-lg bg-destructive/10 p-3 text-sm text-destructive">
          <CircleAlertIcon className="mt-0.5 size-4 shrink-0" />
          <p>
            {instance.creation_step ? (
              <span className="font-medium">Stopped at {describeCreationStep(instance.creation_step)}. </span>
            ) : null}
            {instance.failure_message}
          </p>
        </div>
      ) : null}
      <DeleteInstanceDialog instance={instance} open={isDeleteOpen} onOpenChange={setIsDeleteOpen} />
    </div>
  )
}

/** How to connect while it runs; otherwise what to do first. */
function ConnectCard({ instance }: { instance: Instance }) {
  const isRunning = instance.status === "running" && instance.ssh_command !== null
  let notRunningMessage = "It can be reached once it is running."
  if (instance.status === "stopped") {
    notRunningMessage = "Start it to connect."
  } else if (instance.status === "failed") {
    notRunningMessage = "It failed, so it cannot be reached. Delete it and create a new one."
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Connect</CardTitle>
        <CardDescription>{isRunning ? describeHowInstanceIsReached(instance) : notRunningMessage}</CardDescription>
      </CardHeader>
      {isRunning ? (
        <CardContent>
          <InstanceConnectionDetails instance={instance} />
        </CardContent>
      ) : null}
    </Card>
  )
}

type DetailProps = {
  label: string
  value: string
  /** Shows a copy button next to the value. */
  canCopy?: boolean
  isCode?: boolean
}

function Detail({ label, value, canCopy = false, isCode = false }: DetailProps) {
  return (
    <div className="flex items-center justify-between gap-4 py-2 first:pt-0 last:pb-0">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="flex min-w-0 items-center gap-1 text-right text-sm">
        <span className={isCode ? "font-mono break-all" : "break-words"}>{value}</span>
        {canCopy && value !== "—" ? <CopyButton text={value} label={label} /> : null}
      </dd>
    </div>
  )
}

/** The facts: where it runs, its address, owner and dates. */
function AboutCard({ instance }: { instance: Instance }) {
  const expiry = describeExpiry(instance.expires_at)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Details</CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col divide-y">
          <Detail label="Operating system" value={instance.image_name} />
          <Detail
            label="Size"
            value={`${instance.cpu_cores} CPU · ${instance.memory_in_gigabytes} GB · ${instance.disk_in_gigabytes} GB disk`}
          />
          <Detail label="Mac" value={instance.node_name ?? "—"} />
          <Detail label="IP address" value={instance.ip_address ?? "—"} canCopy isCode />
          <Detail label="Login user" value={instance.ssh_username ?? "—"} isCode />
          <Detail label="Owner" value={instance.owner_full_name} />
          <Detail label="Created" value={formatDateTime(instance.created_at)} />
          <Detail label="Last started" value={formatDateTime(instance.last_started_at)} />
          <Detail label="Last stopped" value={formatDateTime(instance.last_stopped_at)} />
          <Detail
            label="Expires"
            value={
              instance.expires_at === null || expiry === "Expired"
                ? expiry
                : `${expiry} (${formatDateTime(instance.expires_at)})`
            }
          />
          <Detail label="Instance id" value={instance.id} canCopy isCode />
        </dl>
      </CardContent>
    </Card>
  )
}

/** Which of the owner's SSH keys may log in. The owner ticks them; others see the list. */
function SshKeysCard({ instance }: { instance: Instance }) {
  const { data: myProfile } = useMyProfile()
  const { canChangeSshKeys } = useInstancePermissions(instance)
  const isMine = instance.owner_user_id === myProfile?.id

  if (instance.is_shared_with_me && !isMine) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>SSH keys</CardTitle>
          <CardDescription>
            You log in with all of your own keys from{" "}
            <Link href="/settings/ssh-keys" className="underline underline-offset-4">
              Settings › SSH keys
            </Link>
            .
          </CardDescription>
        </CardHeader>
      </Card>
    )
  }
  // Only the owner can tick: the keys are theirs. An admin sees which ones are chosen.
  if (isMine && canChangeSshKeys) {
    return <OwnSshKeysCard instance={instance} />
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>SSH keys</CardTitle>
        <CardDescription>The owner&apos;s keys that may log in. Only the owner can change them.</CardDescription>
      </CardHeader>
      <CardContent>
        <ChosenKeyList instance={instance} />
      </CardContent>
    </Card>
  )
}

function ChosenKeyList({ instance }: { instance: Instance }) {
  if (instance.ssh_keys.length === 0) {
    return <p className="text-sm text-muted-foreground">No key: the owner cannot log in.</p>
  }
  return (
    <ul className="flex flex-col divide-y rounded-lg border">
      {instance.ssh_keys.map((sshKey) => (
        <li key={sshKey.id} className="flex items-center gap-3 px-3 py-2.5">
          <KeyRoundIcon className="size-4 shrink-0 text-muted-foreground" />
          <span className="flex min-w-0 flex-col">
            <span className="truncate text-sm font-medium">{sshKey.name}</span>
            <span className="truncate font-mono text-xs text-muted-foreground">{sshKey.fingerprint}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}

function OwnSshKeysCard({ instance }: { instance: Instance }) {
  const { data: mySshKeys, isPending } = useMySshKeys()
  const changeSshKeys = useChangeInstanceSshKeys()
  // Empty (null) until the person changes a tick: then it shows what is saved.
  const [pickedSshKeyIds, setPickedSshKeyIds] = useState<string[] | null>(null)

  const savedSshKeyIds = instance.ssh_keys.map((sshKey) => sshKey.id)
  const chosenSshKeyIds = pickedSshKeyIds ?? savedSshKeyIds
  const hasChanges =
    pickedSshKeyIds !== null &&
    (pickedSshKeyIds.length !== savedSshKeyIds.length ||
      pickedSshKeyIds.some((sshKeyId) => !savedSshKeyIds.includes(sshKeyId)))

  function save() {
    changeSshKeys.mutate(
      { instanceId: instance.id, sshKeyIds: chosenSshKeyIds },
      {
        onSuccess: () => {
          setPickedSshKeyIds(null)
          toast.success(
            instance.status === "running"
              ? "Saved. The instance gets the new keys within a few seconds."
              : "Saved. The instance gets the new keys when it starts."
          )
        },
        onError: (error) => toast.error(error.message),
      }
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>SSH keys</CardTitle>
        <CardDescription>
          Which of your keys may log in. People you share it with use their own keys.
        </CardDescription>
        {hasChanges ? (
          <CardAction className="flex gap-2">
            <Button variant="ghost" size="sm" onClick={() => setPickedSshKeyIds(null)}>
              Cancel
            </Button>
            <Button size="sm" disabled={chosenSshKeyIds.length === 0 || changeSshKeys.isPending} onClick={save}>
              {changeSshKeys.isPending ? "Saving…" : "Save"}
            </Button>
          </CardAction>
        ) : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {savedSshKeyIds.length === 0 && !hasChanges ? (
          <div className="flex items-start gap-2 rounded-lg bg-amber-500/10 p-3 text-sm text-amber-800 dark:text-amber-300">
            <TriangleAlertIcon className="mt-0.5 size-4 shrink-0" />
            <p>No key of yours may log in, so you cannot connect. Choose one and save.</p>
          </div>
        ) : null}
        {isPending ? (
          <Skeleton className="h-16 w-full" />
        ) : mySshKeys && mySshKeys.length > 0 ? (
          <InstanceSshKeyPicker
            sshKeys={mySshKeys}
            chosenSshKeyIds={chosenSshKeyIds}
            onChange={setPickedSshKeyIds}
            disabled={changeSshKeys.isPending}
          />
        ) : (
          <p className="text-sm text-muted-foreground">
            You have no SSH keys.{" "}
            <Link href="/settings/ssh-keys" className="underline underline-offset-4">
              Add one in Settings
            </Link>
            .
          </p>
        )}
        {hasChanges && chosenSshKeyIds.length === 0 ? (
          <p className="text-xs text-destructive">Choose at least one key, or you cannot log in.</p>
        ) : null}
      </CardContent>
    </Card>
  )
}

/** Who else may log in. The owner (or an admin) manages it in the share dialog. */
function SharingCard({ instance }: { instance: Instance }) {
  const { canShare, canOnlyLeave } = useInstancePermissions(instance)
  const [isShareOpen, setIsShareOpen] = useState(false)
  const shares = useInstanceShares(instance.id, !canOnlyLeave)

  if (canOnlyLeave) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Shared with you</CardTitle>
          <CardDescription>
            {instance.owner_full_name} shared it with you: you can log in, but not start, stop or delete it.
          </CardDescription>
        </CardHeader>
      </Card>
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Shared with</CardTitle>
        <CardDescription>People who may log in over SSH with their own keys.</CardDescription>
        {canShare ? (
          <CardAction>
            <Button variant="outline" size="sm" onClick={() => setIsShareOpen(true)}>
              <Share2Icon /> Share
            </Button>
          </CardAction>
        ) : null}
      </CardHeader>
      <CardContent>
        {shares.isPending ? (
          <Skeleton className="h-10 w-full" />
        ) : shares.data && shares.data.length > 0 ? (
          <ul className="flex flex-col divide-y rounded-lg border">
            {shares.data.map((share) => (
              <li key={share.user_id} className="flex min-w-0 flex-col px-3 py-2">
                <span className="truncate text-sm font-medium">{share.full_name}</span>
                <span className="truncate text-xs text-muted-foreground">{share.email}</span>
              </li>
            ))}
          </ul>
        ) : (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <UsersIcon className="size-4" /> Only the owner can log in.
          </div>
        )}
      </CardContent>
      {canShare ? <ShareInstanceDialog instance={instance} open={isShareOpen} onOpenChange={setIsShareOpen} /> : null}
    </Card>
  )
}
