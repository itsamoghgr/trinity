"use client"

import { useState } from "react"
import { TriangleAlertIcon } from "lucide-react"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"

import { gatewayBaseUrl, useCreateApiKey } from "../api-key-hooks"
import type { ApiKeyLifetime, CreatedApiKey } from "../api-key-types"

const LIFETIME_CHOICES: { value: string; label: string; lifetime: ApiKeyLifetime }[] = [
  { value: "30", label: "30 days", lifetime: 30 },
  { value: "90", label: "90 days", lifetime: 90 },
  { value: "365", label: "1 year", lifetime: 365 },
  { value: "never", label: "Never", lifetime: null },
]

/** Makes an API key, then shows it once, with how to use it. It cannot be shown again, so whoever renders
 * this must keep it mounted while the list of keys changes: the first key turns the empty state into the list. */
export function CreateApiKeyDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (isOpen: boolean) => void
}) {
  const [name, setName] = useState("")
  const [lifetimeChoice, setLifetimeChoice] = useState("90")
  const [createdKey, setCreatedKey] = useState<CreatedApiKey | null>(null)
  const createApiKey = useCreateApiKey()

  function changeOpen(isOpen: boolean) {
    onOpenChange(isOpen)
    if (!isOpen) {
      setName("")
      setLifetimeChoice("90")
      setCreatedKey(null)
      createApiKey.reset()
    }
  }

  function submitKey(event: React.FormEvent) {
    event.preventDefault()
    const lifetime = LIFETIME_CHOICES.find((choice) => choice.value === lifetimeChoice)?.lifetime ?? 90
    createApiKey.mutate({ name: name.trim(), expires_in_days: lifetime }, { onSuccess: setCreatedKey })
  }

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent className="sm:max-w-lg">
        {createdKey ? (
          <div className="flex flex-col gap-5">
            <DialogHeader>
              <DialogTitle>Your new API key</DialogTitle>
              <DialogDescription>
                Copy it now and keep it somewhere safe, such as a password manager. Trinity keeps only a fingerprint of
                it, so it cannot be shown again.
              </DialogDescription>
            </DialogHeader>
            <div className="flex items-center gap-2 rounded-lg border bg-muted/40 p-2 pl-3">
              <code className="min-w-0 flex-1 font-mono text-sm break-all">{createdKey.key}</code>
              <CopyButton text={createdKey.key} label="API key" />
            </div>
            <div className="flex flex-col gap-2 text-sm">
              <p className="font-medium">Using it</p>
              <p className="text-muted-foreground">
                In any tool or SDK made for OpenAI, set the base URL and this key:
              </p>
              <div className="flex items-center gap-2 rounded-lg border bg-muted/40 p-2 pl-3">
                <code className="min-w-0 flex-1 font-mono text-xs break-all">{gatewayBaseUrl()}</code>
                <CopyButton text={gatewayBaseUrl()} label="base URL" />
              </div>
              <p className="text-muted-foreground">
                The model is its name on the Models page, for example mlx-community/Qwen3-4B-4bit.
              </p>
            </div>
            <p className="flex items-start gap-2 rounded-lg bg-primary/8 p-3 text-xs text-foreground">
              <TriangleAlertIcon className="mt-0.5 size-3.5 shrink-0 text-primary" aria-hidden />
              Anyone with this key can use the models as you, and it counts as your usage. Revoke it here if it leaks.
            </p>
            <DialogFooter>
              <Button onClick={() => changeOpen(false)}>I have copied it</Button>
            </DialogFooter>
          </div>
        ) : (
          <form onSubmit={submitKey} className="flex flex-col gap-5">
            <DialogHeader>
              <DialogTitle>Create API key</DialogTitle>
              <DialogDescription>
                For programs that use the models for you, such as an editor or a script. Each key works as you.
              </DialogDescription>
            </DialogHeader>
            <div className="flex flex-col gap-2">
              <Label htmlFor="api-key-name">Name</Label>
              <Input
                id="api-key-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="VS Code on my laptop"
                maxLength={100}
                required
                autoFocus
              />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="api-key-lifetime">Expires after</Label>
              <Select value={lifetimeChoice} onValueChange={setLifetimeChoice}>
                <SelectTrigger id="api-key-lifetime" className="w-40">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {LIFETIME_CHOICES.map((choice) => (
                    <SelectItem key={choice.value} value={choice.value}>
                      {choice.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {createApiKey.error ? (
              <p role="alert" className="text-sm text-destructive">
                {createApiKey.error.message}
              </p>
            ) : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => changeOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={createApiKey.isPending || !name.trim()}>
                {createApiKey.isPending ? "Creating…" : "Create key"}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
