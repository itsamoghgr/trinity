"use client"

import { useMyInstances } from "@/features/instances/instance-hooks"
import { useMySshKeys } from "@/features/ssh-keys/ssh-key-hooks"

export type GettingStartedStep = {
  title: string
  description: string
  isDone: boolean
  link: { label: string; href: string }
}

/** The three first steps, each ticked off by itself once done. Undefined while loading. */
export function useGettingStartedSteps(): GettingStartedStep[] | undefined {
  const sshKeys = useMySshKeys()
  const instances = useMyInstances()
  if (!sshKeys.data || !instances.data) {
    return undefined
  }
  const hasSshKey = sshKeys.data.length > 0
  const hasInstance = instances.data.some((instance) => instance.status !== "deleted")
  const hasRunningInstance = instances.data.some((instance) => instance.status === "running")
  return [
    {
      title: "Add your SSH key",
      description: "So your instances let you in.",
      isDone: hasSshKey,
      link: { label: "Add key", href: "/settings/ssh-keys" },
    },
    {
      title: "Create an instance",
      description: "A Linux machine on the office Mac Studios.",
      isDone: hasInstance,
      link: { label: "Create", href: "/instances" },
    },
    {
      title: "Connect with ssh",
      description: "Copy the ssh command of a running instance into your terminal.",
      isDone: hasRunningInstance,
      link: { label: "View instances", href: "/instances" },
    },
  ]
}
