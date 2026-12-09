"use client"

import { KeyRoundIcon } from "lucide-react"

import { Checkbox } from "@/components/ui/checkbox"

import type { InstanceSshKey } from "../instance-types"

type InstanceSshKeyPickerProps = {
  /** The owner's keys to choose from. */
  sshKeys: InstanceSshKey[]
  chosenSshKeyIds: string[]
  onChange: (chosenSshKeyIds: string[]) => void
  disabled?: boolean
}

/** A tick box per SSH key: which of the owner's keys may log in to the instance. */
export function InstanceSshKeyPicker({ sshKeys, chosenSshKeyIds, onChange, disabled = false }: InstanceSshKeyPickerProps) {
  function changeKey(sshKeyId: string, isChosen: boolean) {
    // Kept in the order the keys are listed, so the result does not depend on the order of the clicks.
    const newChoice = sshKeys
      .map((sshKey) => sshKey.id)
      .filter((candidateId) => (candidateId === sshKeyId ? isChosen : chosenSshKeyIds.includes(candidateId)))
    onChange(newChoice)
  }

  return (
    <ul className="flex flex-col divide-y rounded-lg border">
      {sshKeys.map((sshKey) => {
        const checkboxId = `ssh-key-${sshKey.id}`
        return (
          <li key={sshKey.id}>
            <label htmlFor={checkboxId} className="flex cursor-pointer items-center gap-3 px-3 py-2.5">
              <Checkbox
                id={checkboxId}
                checked={chosenSshKeyIds.includes(sshKey.id)}
                onCheckedChange={(checked) => changeKey(sshKey.id, checked === true)}
                disabled={disabled}
              />
              <KeyRoundIcon className="size-4 shrink-0 text-muted-foreground" />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-sm font-medium">{sshKey.name}</span>
                <span className="truncate font-mono text-xs text-muted-foreground" title={sshKey.fingerprint}>
                  {sshKey.fingerprint}
                </span>
              </span>
            </label>
          </li>
        )
      })}
    </ul>
  )
}
