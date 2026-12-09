"use client"

import { useState } from "react"
import { toast } from "sonner"

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

import { useDeleteInstance } from "../instance-hooks"
import type { Instance } from "../instance-types"

type DeleteInstanceDialogProps = {
  instance: Instance
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** Deleting cannot be undone, so the person types the instance's name to confirm. */
export function DeleteInstanceDialog({ instance, open, onOpenChange }: DeleteInstanceDialogProps) {
  const [typedName, setTypedName] = useState("")
  const deleteInstance = useDeleteInstance()

  function changeOpen(isOpen: boolean) {
    onOpenChange(isOpen)
    if (!isOpen) {
      setTypedName("")
    }
  }

  function confirmDelete(event: React.FormEvent) {
    event.preventDefault()
    deleteInstance.mutate(instance.id, {
      onSuccess: () => {
        toast.success(`Deleting "${instance.name}".`)
        changeOpen(false)
      },
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <AlertDialog open={open} onOpenChange={changeOpen}>
      <AlertDialogContent>
        <form onSubmit={confirmDelete} className="flex flex-col gap-5">
          <AlertDialogHeader>
            <AlertDialogTitle>Delete &ldquo;{instance.name}&rdquo;?</AlertDialogTitle>
            <AlertDialogDescription>
              The machine and everything on its disk are removed for good. This cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="flex flex-col gap-2">
            <Label htmlFor="confirm-instance-name">
              Type <span className="font-mono font-semibold">{instance.name}</span> to confirm
            </Label>
            <Input
              id="confirm-instance-name"
              value={typedName}
              onChange={(event) => setTypedName(event.target.value)}
              autoComplete="off"
              spellCheck={false}
              className="font-mono"
              autoFocus
            />
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel type="button">Cancel</AlertDialogCancel>
            <Button
              type="submit"
              variant="destructive"
              disabled={typedName !== instance.name || deleteInstance.isPending}
            >
              {deleteInstance.isPending ? "Deleting…" : "Delete instance"}
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  )
}
