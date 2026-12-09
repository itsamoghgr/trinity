"use client"

import { useState } from "react"
import { useRouter } from "next/navigation"
import { LinkIcon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { TrinityDots } from "@/components/layout/trinity-logo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"

import { useSession, useSetNewPassword } from "../session-hooks"

const MINIMUM_PASSWORD_LENGTH = 8

/** Where invite and password reset links land. The link itself logs the person in. */
export function SetPasswordForm() {
  const router = useRouter()
  const session = useSession()
  const setNewPassword = useSetNewPassword()
  const [password, setPassword] = useState("")
  const [passwordAgain, setPasswordAgain] = useState("")

  const isTooShort = password.length > 0 && password.length < MINIMUM_PASSWORD_LENGTH
  const doNotMatch = passwordAgain.length > 0 && password !== passwordAgain
  const canSubmit = password.length >= MINIMUM_PASSWORD_LENGTH && password === passwordAgain

  function submitPassword(event: React.FormEvent) {
    event.preventDefault()
    setNewPassword.mutate(password, {
      onSuccess: () => {
        toast.success("Your password is set. Welcome to Trinity!")
        router.replace("/")
      },
    })
  }

  if (session.status === "loading") {
    return <Skeleton className="h-96 w-full max-w-sm rounded-xl" />
  }

  if (session.status === "signed-out") {
    return (
      <Card className="w-full max-w-sm text-center">
        <CardHeader>
          <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-muted">
            <LinkIcon className="size-6 text-muted-foreground" />
          </div>
          <CardTitle className="text-2xl font-bold tracking-[-0.025em]">This link no longer works</CardTitle>
          <CardDescription>
            Links can be used once and expire after a while. Ask an admin to send you a new one.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="outline" onClick={() => router.replace("/login")}>
            Go to log in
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
        <CardTitle className="text-xl">Choose your password</CardTitle>
        <CardDescription>For {session.email}. Use at least {MINIMUM_PASSWORD_LENGTH} characters.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submitPassword} className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label htmlFor="new-password">New password</Label>
            <Input
              id="new-password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="new-password"
              aria-invalid={isTooShort}
              autoFocus
            />
            {isTooShort ? (
              <p className="text-xs text-destructive">At least {MINIMUM_PASSWORD_LENGTH} characters.</p>
            ) : null}
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="new-password-again">Type it again</Label>
            <Input
              id="new-password-again"
              type="password"
              value={passwordAgain}
              onChange={(event) => setPasswordAgain(event.target.value)}
              autoComplete="new-password"
              aria-invalid={doNotMatch}
            />
            {doNotMatch ? <p className="text-xs text-destructive">The passwords do not match.</p> : null}
          </div>
          {setNewPassword.error ? (
            <p role="alert" className="text-sm text-destructive">
              {setNewPassword.error.message}
            </p>
          ) : null}
          <Button type="submit" disabled={!canSubmit || setNewPassword.isPending}>
            {setNewPassword.isPending ? "Saving…" : "Save password and continue"}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}
