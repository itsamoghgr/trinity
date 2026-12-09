"use client"

import { useState } from "react"
import Link from "next/link"
import { MailCheckIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { TrinityDots } from "@/components/layout/trinity-logo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"

import { useSubmitAccessRequest } from "../access-request-hooks"

const EMAIL_ADDRESS_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/** The public form for people without an account. An admin reviews the request. */
export function RequestAccessForm() {
  const submitAccessRequest = useSubmitAccessRequest()
  const [email, setEmail] = useState("")
  const [fullName, setFullName] = useState("")
  const [reason, setReason] = useState("")

  const canSubmit =
    EMAIL_ADDRESS_PATTERN.test(email.trim()) && fullName.trim() !== "" && !submitAccessRequest.isPending

  function submitRequest(event: React.FormEvent) {
    event.preventDefault()
    submitAccessRequest.mutate({ email: email.trim(), full_name: fullName.trim(), reason: reason.trim() })
  }

  if (submitAccessRequest.isSuccess) {
    return (
      <Card className="w-full max-w-sm text-center">
        <CardHeader>
          <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-muted">
            <MailCheckIcon className="size-6 text-muted-foreground" />
          </div>
          <CardTitle className="text-2xl font-bold tracking-[-0.025em]">Request sent</CardTitle>
          <CardDescription>
            An admin will look at it. When it is approved, they send you a link to choose your password.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="outline" asChild>
            <Link href="/login">Back to log in</Link>
          </Button>
        </CardContent>
      </Card>
    )
  }

  return (
    <Card className="w-full max-w-sm">
      <CardHeader className="text-center">
        <div className="mx-auto mb-3">
          <TrinityDots size="large" />
        </div>
        <CardTitle className="text-xl">Request access</CardTitle>
        <CardDescription>Ask for a Trinity account. An admin approves it.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submitRequest} className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label htmlFor="request-full-name">Full name</Label>
            <Input
              id="request-full-name"
              value={fullName}
              onChange={(event) => setFullName(event.target.value)}
              autoComplete="name"
              maxLength={200}
              required
              autoFocus
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="request-email">Work email</Label>
            <Input
              id="request-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="email"
              required
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="request-reason">
              What do you need it for? <span className="font-normal text-muted-foreground">(optional)</span>
            </Label>
            <Textarea
              id="request-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              maxLength={1000}
              rows={3}
            />
          </div>
          {submitAccessRequest.error ? (
            <p role="alert" className="text-sm text-destructive">
              {submitAccessRequest.error.message}
            </p>
          ) : null}
          <Button type="submit" disabled={!canSubmit}>
            {submitAccessRequest.isPending ? "Sending…" : "Send request"}
          </Button>
          <p className="text-center text-xs text-muted-foreground">
            Already have an account?{" "}
            <Link href="/login" className="font-medium text-foreground underline underline-offset-4">
              Log in
            </Link>
          </p>
        </form>
      </CardContent>
    </Card>
  )
}
