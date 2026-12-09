"use client"

import { useEffect, useState } from "react"

import { Progress } from "@/components/ui/progress"

import { CHANGING_STATUSES, CREATION_STEPS, type CreationStep, type Instance } from "../instance-types"

const MILLISECONDS_IN_A_SECOND = 1000

const CREATION_STEP_LABELS: Record<CreationStep, string> = {
  getting_image: "Getting the base image",
  starting: "Starting",
  waiting_for_network: "Waiting for its network address",
  adding_ssh_keys: "Adding your SSH keys",
}

const OTHER_STATUS_LABELS: Partial<Record<Instance["status"], string>> = {
  pending: "Waiting to start creating",
  starting: "Starting",
  stopping: "Stopping",
  deleting: "Deleting",
}

/** "Step 2 of 4: Starting", also used to say where creating stopped when it failed. */
export function describeCreationStep(creationStep: CreationStep): string {
  return `Step ${CREATION_STEPS.indexOf(creationStep) + 1} of ${CREATION_STEPS.length}: ${CREATION_STEP_LABELS[creationStep]}`
}

/** "0:42", "12:05" or "1:03:20". */
function formatElapsedTime(milliseconds: number): string {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / MILLISECONDS_IN_A_SECOND))
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = String(totalSeconds % 60).padStart(2, "0")
  return hours > 0 ? `${hours}:${String(minutes).padStart(2, "0")}:${seconds}` : `${minutes}:${seconds}`
}

/** The time now, updated every second, so the elapsed time counts up on screen. */
function useCurrentTime(): number {
  const [currentTime, setCurrentTime] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setCurrentTime(Date.now()), MILLISECONDS_IN_A_SECOND)
    return () => window.clearInterval(timer)
  }, [])
  return currentTime
}

/**
 * Under the status of an instance that is being created, started, stopped or deleted:
 * the current step, a bar, and how long it has taken so far.
 * The bar shows a real percentage while the base image downloads; otherwise it moves without a number,
 * because nobody knows how long the step will take.
 * Shows nothing for an instance that is not changing, so its timer does not run.
 */
export function InstanceProgress({ instance, isFullWidth = false }: InstanceProgressProps) {
  if (!CHANGING_STATUSES.includes(instance.status)) {
    return null
  }
  return <ChangingInstanceProgress instance={instance} isFullWidth={isFullWidth} />
}

type InstanceProgressProps = {
  instance: Instance
  /** Fills the space it is given (the instance's page). Without it, a fixed width that fits a list column. */
  isFullWidth?: boolean
}

function ChangingInstanceProgress({ instance, isFullWidth }: Required<InstanceProgressProps>) {
  const currentTime = useCurrentTime()

  const isCreating = instance.status === "creating" && instance.creation_step !== null
  // Creating counts from the click on Create; the other actions from when they began.
  const startedAt = instance.status === "pending" || instance.status === "creating" ? instance.created_at : instance.status_changed_at
  const elapsedTime = formatElapsedTime(currentTime - new Date(startedAt).getTime())
  const isDownloading = isCreating && instance.creation_step === "getting_image" && instance.download_percent !== null

  let stepLabel = OTHER_STATUS_LABELS[instance.status] ?? "Working"
  let stepCount: string | null = null
  if (isCreating && instance.creation_step !== null) {
    stepLabel = CREATION_STEP_LABELS[instance.creation_step]
    stepCount = `Step ${CREATION_STEPS.indexOf(instance.creation_step) + 1} of ${CREATION_STEPS.length}`
  }

  return (
    <div className={`mt-1.5 flex flex-col gap-1 ${isFullWidth ? "w-full" : "w-56"}`} aria-live="polite">
      <div className="flex items-baseline justify-between gap-2 text-xs text-muted-foreground">
        <span className="truncate">
          {stepCount ? <span className="font-medium text-foreground">{stepCount}: </span> : null}
          {stepLabel}
          {isDownloading ? ` · ${instance.download_percent}%` : null}
        </span>
        <span className="shrink-0 tabular-nums" title="Time so far">
          {elapsedTime}
        </span>
      </div>
      {isDownloading ? (
        <Progress
          value={instance.download_percent ?? 0}
          aria-label={`Downloading the base image: ${instance.download_percent}%`}
          className="h-1.5 bg-primary/15 [&>[data-slot=progress-indicator]]:sheen"
        />
      ) : (
        <div
          role="progressbar"
          aria-label={`${stepLabel}, still working`}
          className="h-1.5 w-full rounded-full bg-primary/40 sheen"
        />
      )}
      {isCreating && instance.creation_step === "getting_image" ? (
        <p className="text-xs text-muted-foreground">
          The first instance on a Mac downloads {instance.image_name} (several GB). Later ones take about a minute.
        </p>
      ) : null}
    </div>
  )
}
