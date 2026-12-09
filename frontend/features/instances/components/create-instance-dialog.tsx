"use client"

import { useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { PlusIcon, TriangleAlertIcon } from "lucide-react"
import { toast } from "sonner"

import { LoadingSpinner } from "@/components/shared/loading-spinner"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useMySshKeys } from "@/features/ssh-keys/ssh-key-hooks"

import { useCreateInstance, useInstanceImages, useMyInstanceUsage, useMyInstances } from "../instance-hooks"
import type { InstanceSize } from "../instance-types"
import { fitsWithin, InstanceSizePicker, SIZE_PRESETS, type SizePresetName } from "./instance-size-picker"
import { InstanceSshKeyPicker } from "./instance-ssh-key-picker"

const INSTANCE_NAME_PATTERN = /^[a-z][a-z0-9-]{0,39}$/

/** "instance-1", or the next free number. */
function suggestInstanceName(takenNames: string[]): string {
  let number = takenNames.length + 1
  while (takenNames.includes(`instance-${number}`)) {
    number += 1
  }
  return `instance-${number}`
}

export function CreateInstanceDialog({ trigger }: { trigger?: React.ReactNode }) {
  const [open, setOpen] = useState(false)

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {trigger ?? (
          <Button>
            <PlusIcon /> Create instance
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        {/* Mounted only while open, so the form starts fresh every time. */}
        {open ? <CreateInstanceForm onDone={() => setOpen(false)} /> : null}
      </DialogContent>
    </Dialog>
  )
}

function CreateInstanceForm({ onDone }: { onDone: () => void }) {
  const router = useRouter()
  const { data: instances = [] } = useMyInstances()
  const { data: images = [] } = useInstanceImages()
  const { data: sshKeys } = useMySshKeys()
  const { usage } = useMyInstanceUsage()
  const createInstance = useCreateInstance()

  const [name, setName] = useState(() =>
    suggestInstanceName(instances.filter((instance) => instance.status !== "deleted").map((instance) => instance.name))
  )
  const [chosenImageId, setChosenImageId] = useState<string | undefined>(undefined)
  const [presetName, setPresetName] = useState<SizePresetName>("small")
  const [size, setSize] = useState<InstanceSize>(SIZE_PRESETS.small)
  // Empty (null) until the person changes the ticks: then all of their keys are chosen.
  const [pickedSshKeyIds, setPickedSshKeyIds] = useState<string[] | null>(null)

  const imageId = chosenImageId ?? images[0]?.id
  const image = images.find((candidate) => candidate.id === imageId)
  // Without a limit nothing is left over to count; the Macs' free capacity is checked when creating.
  const leftOver = (maximum: number | null, used: number) => (maximum === null ? Infinity : maximum - used)
  const remaining: InstanceSize = usage
    ? {
        cpu_cores: leftOver(usage.maximum.cpu_cores, usage.used.cpu_cores),
        memory_in_gigabytes: leftOver(usage.maximum.memory_in_gigabytes, usage.used.memory_in_gigabytes),
        disk_in_gigabytes: leftOver(usage.maximum.disk_in_gigabytes, usage.used.disk_in_gigabytes),
      }
    : size
  const hasNoLimits = Object.values(remaining).every((amount) => amount === Infinity)
  const maximumInstances = usage?.maximum.instances ?? null
  const hasNoInstancesLeft = usage && maximumInstances !== null ? usage.used.instances >= maximumInstances : false
  const describeLeftOver = (amount: number, unit: string) => (amount === Infinity ? `no limit ${unit}` : `${amount} ${unit}`)
  const hasNoSshKeys = sshKeys !== undefined && sshKeys.length === 0
  const chosenSshKeyIds = pickedSshKeyIds ?? (sshKeys ?? []).map((sshKey) => sshKey.id)
  const hasNoKeyChosen = !hasNoSshKeys && sshKeys !== undefined && chosenSshKeyIds.length === 0
  const isNameValid = INSTANCE_NAME_PATTERN.test(name)
  const canCreate =
    isNameValid &&
    image !== undefined &&
    fitsWithin(size, remaining) &&
    !hasNoInstancesLeft &&
    !hasNoKeyChosen &&
    !createInstance.isPending

  function submitInstance(event: React.FormEvent) {
    event.preventDefault()
    if (!imageId) {
      return
    }
    createInstance.mutate(
      { name, image_id: imageId, ...size, ...(sshKeys && sshKeys.length > 0 ? { ssh_key_ids: chosenSshKeyIds } : {}) },
      {
        onSuccess: (instance) => {
          toast.success(`Creating "${instance.name}". This takes a minute or two.`)
          onDone()
          // Its page shows each step while it is being created.
          router.push(`/instances/${instance.id}`)
        },
      }
    )
  }

  return (
    <form onSubmit={submitInstance} className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>Create instance</DialogTitle>
        <DialogDescription>A Linux machine on one of the office Mac Studios, only for you.</DialogDescription>
      </DialogHeader>

      {hasNoSshKeys ? (
        <div className="flex items-start gap-3 rounded-lg bg-amber-500/10 p-3 text-sm text-amber-800 dark:text-amber-300">
          <TriangleAlertIcon className="mt-0.5 size-4 shrink-0" />
          <p>
            You have no SSH key yet, so you will not be able to connect.{" "}
            <Link href="/settings/ssh-keys" className="font-medium underline underline-offset-4" onClick={onDone}>
              Add an SSH key first
            </Link>
            .
          </p>
        </div>
      ) : null}

      <div className="flex flex-col gap-2">
        <Label htmlFor="instance-name">Name</Label>
        <Input
          id="instance-name"
          value={name}
          onChange={(event) => setName(event.target.value.toLowerCase())}
          maxLength={40}
          aria-invalid={!isNameValid}
          spellCheck={false}
          className="font-mono"
          autoFocus
        />
        <p className={isNameValid ? "text-xs text-muted-foreground" : "text-xs text-destructive"}>
          Starts with a letter; only lowercase letters, numbers and dashes.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="instance-image">Operating system</Label>
        <Select value={imageId} onValueChange={setChosenImageId}>
          <SelectTrigger id="instance-image" className="w-full">
            <SelectValue placeholder="Loading…" />
          </SelectTrigger>
          <SelectContent>
            {images.map((candidate) => (
              <SelectItem key={candidate.id} value={candidate.id}>
                {candidate.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex items-baseline justify-between gap-2">
          <Label>Size</Label>
          {usage && !hasNoLimits ? (
            <span className="text-xs text-muted-foreground">
              Left: {describeLeftOver(remaining.cpu_cores, "CPU")} ·{" "}
              {describeLeftOver(remaining.memory_in_gigabytes, "GB memory")} ·{" "}
              {describeLeftOver(remaining.disk_in_gigabytes, "GB disk")}
            </span>
          ) : null}
        </div>
        <InstanceSizePicker
          presetName={presetName}
          size={size}
          remaining={remaining}
          minimumDiskInGigabytes={image?.minimum_disk_in_gigabytes ?? 10}
          onChange={(newPresetName, newSize) => {
            setPresetName(newPresetName)
            setSize(newSize)
          }}
        />
      </div>

      {sshKeys && sshKeys.length > 1 ? (
        <div className="flex flex-col gap-2">
          <Label htmlFor="instance-ssh-keys">SSH keys that may log in</Label>
          <InstanceSshKeyPicker
            id="instance-ssh-keys"
            sshKeys={sshKeys}
            chosenSshKeyIds={chosenSshKeyIds}
            onChange={setPickedSshKeyIds}
          />
          <p className={hasNoKeyChosen ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
            {hasNoKeyChosen
              ? "Choose at least one key, or you cannot log in."
              : "You can change this later on the instance's page."}
          </p>
        </div>
      ) : null}

      {hasNoInstancesLeft ? (
        <p role="alert" className="text-sm text-destructive">
          You already have {maximumInstances} instances, your limit. Delete one or ask an admin for more.
        </p>
      ) : null}
      {createInstance.error ? (
        <p role="alert" className="text-sm text-destructive">
          {createInstance.error.message}
        </p>
      ) : null}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        {/* While it is being sent, the button turns dark so the red spinner shows on it. */}
        <Button
          type="submit"
          disabled={!canCreate}
          aria-busy={createInstance.isPending}
          className={createInstance.isPending ? "bg-foreground text-background disabled:opacity-100" : undefined}
        >
          {createInstance.isPending ? (
            <>
              <LoadingSpinner /> Creating…
            </>
          ) : (
            "Create instance"
          )}
        </Button>
      </DialogFooter>
    </form>
  )
}
