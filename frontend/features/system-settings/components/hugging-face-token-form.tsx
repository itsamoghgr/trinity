"use client"

import { useState } from "react"
import { CircleCheckIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"

import { useSystemSettings, useUpdateSystemSettings } from "../system-settings-hooks"

/**
 * Trinity's Hugging Face token, for gated models such as Llama. Write-only: once saved it is never shown
 * again, only whether there is one. The Macs get a new token within minutes, without restarting anything.
 */
export function HuggingFaceTokenForm() {
  const { data: systemSettings, isPending } = useSystemSettings()
  const updateSystemSettings = useUpdateSystemSettings()
  const [newToken, setNewToken] = useState("")
  const [isRemoveOpen, setIsRemoveOpen] = useState(false)

  if (isPending || !systemSettings) {
    return <Skeleton className="h-56 w-full rounded-xl" />
  }
  const hasToken = systemSettings.has_hugging_face_token
  const trimmedToken = newToken.trim()
  const isValid = trimmedToken.length >= 8 && !/\s/.test(trimmedToken)

  function save(event: React.FormEvent) {
    event.preventDefault()
    updateSystemSettings.mutate(
      { hugging_face_token: trimmedToken },
      {
        onSuccess: () => {
          setNewToken("")
          toast.success("Token saved. The Macs use it for downloads within 5 minutes.")
        },
        onError: (error) => toast.error(error.message),
      }
    )
  }

  function remove() {
    updateSystemSettings.mutate(
      { hugging_face_token: null },
      {
        onSuccess: () => toast.success("Token removed. Only public models can be added from now on."),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  return (
    <Card>
      <form onSubmit={save} className="flex flex-col gap-6">
        <CardHeader>
          <CardTitle>Hugging Face token</CardTitle>
          <CardDescription>
            Needed only for gated models, such as Llama. Create a token with Read access under huggingface.co › Settings
            › Access Tokens, and accept each gated model&apos;s terms with the same account.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex max-w-xl flex-col gap-4">
          {hasToken ? (
            <p className="flex items-center gap-2 text-sm">
              <CircleCheckIcon className="size-4 shrink-0 text-emerald-600 dark:text-emerald-400" />A token is saved. It
              is not shown again; paste a new one to replace it.
            </p>
          ) : (
            <p className="text-sm text-muted-foreground">No token is saved, so only public models can be added.</p>
          )}
          <div className="flex flex-col gap-2">
            <Label htmlFor="hugging-face-token">{hasToken ? "New token" : "Token"}</Label>
            <Input
              id="hugging-face-token"
              type="password"
              autoComplete="off"
              spellCheck={false}
              placeholder="hf_…"
              className="font-mono"
              value={newToken}
              aria-invalid={newToken !== "" && !isValid}
              onChange={(event) => setNewToken(event.target.value)}
            />
            {newToken !== "" && !isValid ? (
              <p className="text-sm text-destructive">A token is one word without spaces, at least 8 characters.</p>
            ) : null}
          </div>
        </CardContent>
        <CardFooter className="gap-2">
          <Button type="submit" disabled={!isValid || updateSystemSettings.isPending}>
            {updateSystemSettings.isPending ? "Saving…" : hasToken ? "Replace token" : "Save token"}
          </Button>
          {hasToken ? (
            <Button
              type="button"
              variant="outline"
              disabled={updateSystemSettings.isPending}
              onClick={() => setIsRemoveOpen(true)}
            >
              Remove token
            </Button>
          ) : null}
        </CardFooter>
      </form>
      <ConfirmDialog
        open={isRemoveOpen}
        onOpenChange={setIsRemoveOpen}
        title="Remove the Hugging Face token?"
        description="Gated models can no longer be added or downloaded. Models already on the Macs keep working."
        confirmLabel="Remove token"
        onConfirm={remove}
        isDestructive
      />
    </Card>
  )
}
