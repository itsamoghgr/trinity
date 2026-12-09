"use client"

import { ChevronDownIcon, KeyRoundIcon } from "lucide-react"

import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { cn } from "@/lib/utils"

import type { InstanceSshKey } from "../instance-types"

type InstanceSshKeyPickerProps = {
  /** The owner's keys to choose from. */
  sshKeys: InstanceSshKey[]
  chosenSshKeyIds: string[]
  onChange: (chosenSshKeyIds: string[]) => void
  disabled?: boolean
  /** For a Label's htmlFor. */
  id?: string
}

/** What the closed dropdown shows: the chosen keys' names, or how many when they do not fit. */
function describeChoice(sshKeys: InstanceSshKey[], chosenSshKeyIds: string[]): string {
  const chosenKeys = sshKeys.filter((sshKey) => chosenSshKeyIds.includes(sshKey.id))
  if (chosenKeys.length === 0) {
    return "No key chosen"
  }
  if (chosenKeys.length === sshKeys.length && sshKeys.length > 1) {
    return `All ${sshKeys.length} keys`
  }
  if (chosenKeys.length <= 2) {
    return chosenKeys.map((sshKey) => sshKey.name).join(", ")
  }
  return `${chosenKeys.length} of ${sshKeys.length} keys`
}

/** A dropdown with a tick per SSH key: which of the owner's keys may log in to the instance. */
export function InstanceSshKeyPicker({ sshKeys, chosenSshKeyIds, onChange, disabled = false, id }: InstanceSshKeyPickerProps) {
  function changeKey(sshKeyId: string, isChosen: boolean) {
    // Kept in the order the keys are listed, so the result does not depend on the order of the clicks.
    const newChoice = sshKeys
      .map((sshKey) => sshKey.id)
      .filter((candidateId) => (candidateId === sshKeyId ? isChosen : chosenSshKeyIds.includes(candidateId)))
    onChange(newChoice)
  }

  const hasNoKeyChosen = chosenSshKeyIds.length === 0

  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger
        id={id}
        disabled={disabled}
        aria-invalid={hasNoKeyChosen}
        className={cn(
          "flex h-9 w-full items-center gap-2 rounded-3xl border border-transparent bg-input/50 px-3 text-left text-sm outline-none transition-[color,box-shadow,background-color] focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30 disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20",
          hasNoKeyChosen && "text-muted-foreground"
        )}
      >
        <KeyRoundIcon className="size-4 shrink-0 text-muted-foreground" />
        <span className="min-w-0 flex-1 truncate">{describeChoice(sshKeys, chosenSshKeyIds)}</span>
        <ChevronDownIcon className="size-4 shrink-0 text-muted-foreground" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start">
        {sshKeys.map((sshKey) => (
          <DropdownMenuCheckboxItem
            key={sshKey.id}
            checked={chosenSshKeyIds.includes(sshKey.id)}
            onCheckedChange={(checked) => changeKey(sshKey.id, checked === true)}
            // Stays open, so several keys can be ticked in one go.
            onSelect={(event) => event.preventDefault()}
          >
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="truncate">{sshKey.name}</span>
              <span className="truncate font-mono text-xs font-normal text-muted-foreground" title={sshKey.fingerprint}>
                {sshKey.fingerprint}
              </span>
            </span>
          </DropdownMenuCheckboxItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
