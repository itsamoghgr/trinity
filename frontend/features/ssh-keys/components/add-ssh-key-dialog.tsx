"use client"

import { useState } from "react"
import { PlusIcon } from "lucide-react"
import { toast } from "sonner"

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
import { Textarea } from "@/components/ui/textarea"

import { useAddSshKey } from "../ssh-key-hooks"

/** Reads the comment at the end of a public key ("you@laptop") to suggest a name. */
function suggestKeyName(publicKey: string): string {
  const keyParts = publicKey.trim().split(/\s+/)
  return keyParts.length >= 3 ? keyParts.slice(2).join(" ").slice(0, 100) : ""
}

export function AddSshKeyDialog({ trigger }: { trigger?: React.ReactNode }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState("")
  const [publicKey, setPublicKey] = useState("")
  const addSshKey = useAddSshKey()

  function changeOpen(isOpen: boolean) {
    setOpen(isOpen)
    if (!isOpen) {
      setName("")
      setPublicKey("")
      addSshKey.reset()
    }
  }

  function changePublicKey(newPublicKey: string) {
    setPublicKey(newPublicKey)
    if (name === "" || name === suggestKeyName(publicKey)) {
      setName(suggestKeyName(newPublicKey))
    }
  }

  function submitKey(event: React.FormEvent) {
    event.preventDefault()
    addSshKey.mutate(
      { name: name.trim(), public_key: publicKey.trim() },
      {
        onSuccess: (sshKey) => {
          toast.success(`SSH key "${sshKey.name}" was added.`)
          changeOpen(false)
        },
      }
    )
  }

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogTrigger asChild>
        {trigger ?? (
          <Button>
            <PlusIcon /> Add SSH key
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <form onSubmit={submitKey} className="flex flex-col gap-5">
          <DialogHeader>
            <DialogTitle>Add SSH key</DialogTitle>
            <DialogDescription>
              Your key is copied into every new instance, so you can connect with ssh. Only the public part is
              needed; never paste a private key.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-2">
            <Label htmlFor="public-key">Public key</Label>
            <Textarea
              id="public-key"
              value={publicKey}
              onChange={(event) => changePublicKey(event.target.value)}
              placeholder="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA… you@laptop"
              className="min-h-28 font-mono text-xs break-all"
              spellCheck={false}
              required
              autoFocus
            />
            <div className="rounded-lg bg-muted/50 p-3 text-xs text-muted-foreground">
              <p>
                On your Mac or Linux computer, run{" "}
                <code className="rounded bg-muted px-1 font-mono text-foreground">cat ~/.ssh/id_ed25519.pub</code>{" "}
                and paste the result.
              </p>
              <p className="mt-1">
                No key yet? Run{" "}
                <code className="rounded bg-muted px-1 font-mono text-foreground">ssh-keygen -t ed25519</code> first.
              </p>
            </div>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="key-name">Name</Label>
            <Input
              id="key-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Work laptop"
              maxLength={100}
              required
            />
          </div>
          {addSshKey.error ? (
            <p role="alert" className="text-sm text-destructive">
              {addSshKey.error.message}
            </p>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => changeOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={addSshKey.isPending || !publicKey.trim() || !name.trim()}>
              {addSshKey.isPending ? "Adding…" : "Add key"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
