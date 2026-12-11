"use client"

import { useState } from "react"
import { HourglassIcon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"

import { useSubmitMacAccessRequest } from "../mac-account-hooks"
import type { MacAccessRequest } from "../mac-account-types"

function formatDate(isoDate: string): string {
  return new Date(isoDate).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })
}

/** For people without access: ask for it, or see that the request is waiting or was turned down. */
export function RequestMacAccessCard({ latestRequest }: { latestRequest: MacAccessRequest | null }) {
  const submitRequest = useSubmitMacAccessRequest()
  const [reason, setReason] = useState("")

  if (latestRequest?.status === "pending") {
    return (
      <Card>
        <CardHeader>
          <div className="mb-1 flex size-10 items-center justify-center rounded-full bg-muted">
            <HourglassIcon className="size-5 text-muted-foreground" />
          </div>
          <CardTitle>Your request is waiting for an admin</CardTitle>
          <CardDescription>
            You asked on {formatDate(latestRequest.created_at)}. Once it is approved, your account appears on every
            Mac within a minute, and this page shows how to log in.
          </CardDescription>
        </CardHeader>
      </Card>
    )
  }

  function askForAccess(event: React.FormEvent) {
    event.preventDefault()
    submitRequest.mutate(reason.trim(), {
      onSuccess: () => toast.success("Request sent. An admin will look at it."),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Log in to the Macs themselves</CardTitle>
        <CardDescription>
          With access, you get your own macOS account on every Mac, reached with ssh: the GPU, Metal, MLX and
          everything macOS has, without a VM in between. An admin decides who gets it.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {latestRequest?.status === "rejected" ? (
          <p className="mb-4 text-sm text-muted-foreground">
            Your last request was turned down on {formatDate(latestRequest.reviewed_at ?? latestRequest.created_at)}.
            You can ask again, for example with more about what you need it for.
          </p>
        ) : null}
        <form onSubmit={askForAccess} className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            <Label htmlFor="mac-access-reason">What do you need it for? (optional)</Label>
            <Textarea
              id="mac-access-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              maxLength={1000}
              rows={3}
              placeholder="For example: training with MLX on the GPU"
            />
          </div>
          <Button type="submit" className="self-start" disabled={submitRequest.isPending}>
            {submitRequest.isPending ? "Asking…" : "Ask for access"}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}
