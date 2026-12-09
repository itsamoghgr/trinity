"use client"

import { useState } from "react"
import { UserMinusIcon, UsersIcon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"

import { useInstanceShares, useShareInstance, useUnshareInstance } from "../instance-hooks"
import type { Instance } from "../instance-types"

type ShareInstanceDialogProps = {
  instance: Instance
  open: boolean
  onOpenChange: (open: boolean) => void
}

/**
 * The owner lets co-workers log in to the instance over SSH, by their Trinity email.
 * They cannot start, stop, delete or share it; the owner can take their access away here at any time.
 */
export function ShareInstanceDialog({ instance, open, onOpenChange }: ShareInstanceDialogProps) {
  const [email, setEmail] = useState("")
  const shares = useInstanceShares(instance.id, open)
  const shareInstance = useShareInstance()
  const unshareInstance = useUnshareInstance()

  function changeOpen(isOpen: boolean) {
    onOpenChange(isOpen)
    if (!isOpen) {
      setEmail("")
      shareInstance.reset()
    }
  }

  function share(event: React.FormEvent) {
    event.preventDefault()
    shareInstance.mutate(
      { instanceId: instance.id, email: email.trim() },
      {
        onSuccess: (share) => {
          toast.success(`${share.full_name} can now log in to "${instance.name}".`)
          setEmail("")
        },
      }
    )
  }

  function unshare(userId: string, fullName: string) {
    unshareInstance.mutate(
      { instanceId: instance.id, userId },
      {
        onSuccess: () => toast.success(`${fullName} can no longer log in to "${instance.name}".`),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Share &ldquo;{instance.name}&rdquo;</DialogTitle>
          <DialogDescription>
            People you add can log in over SSH with their own keys, as admin with sudo. Only you can start, stop,
            delete or share it.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={share} className="flex flex-col gap-2">
          <Label htmlFor="share-email">Co-worker&apos;s Trinity email</Label>
          <div className="flex gap-2">
            <Input
              id="share-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="name@company.com"
              autoComplete="off"
              autoFocus
            />
            <Button type="submit" disabled={email.trim() === "" || shareInstance.isPending}>
              {shareInstance.isPending ? "Sharing…" : "Share"}
            </Button>
          </div>
          {shareInstance.error ? (
            <p role="alert" className="text-sm text-destructive">
              {shareInstance.error.message}
            </p>
          ) : null}
          {instance.status !== "running" ? (
            <p className="text-xs text-muted-foreground">
              They can log in once the instance is running; their keys are added then.
            </p>
          ) : null}
        </form>

        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium">People with access</p>
          {shares.isPending ? (
            <Skeleton className="h-10 w-full" />
          ) : shares.data && shares.data.length > 0 ? (
            <ul className="divide-y rounded-lg border">
              {shares.data.map((share) => (
                <li key={share.user_id} className="flex items-center gap-3 px-3 py-2">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{share.full_name}</p>
                    <p className="truncate text-xs text-muted-foreground">{share.email}</p>
                  </div>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Remove ${share.full_name}`}
                    title="Remove their access"
                    disabled={unshareInstance.isPending}
                    onClick={() => unshare(share.user_id, share.full_name)}
                  >
                    <UserMinusIcon />
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <div className="flex items-center gap-2 rounded-lg border border-dashed px-3 py-3 text-sm text-muted-foreground">
              <UsersIcon className="size-4" /> Only you can log in.
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
