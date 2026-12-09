"use client"

import { useState } from "react"
import { useRouter } from "next/navigation"
import { CircleCheckIcon, LinkIcon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { TrinityDots } from "@/components/layout/trinity-logo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"

import { useCreateFirstAdmin, useFirstAdminStatus } from "../session-hooks"

const MINIMUM_PASSWORD_LENGTH = 8
// A simple shape check only, the same as the backend's.
const EMAIL_ADDRESS_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/**
 * The setup page after installing Trinity: the first admin fills in their name, email and password.
 * setupCode comes from the link the install printed; the backend refuses the form without it.
 */
export function FirstAdminForm({ setupCode }: { setupCode: string }) {
  const router = useRouter()
  const firstAdminStatus = useFirstAdminStatus()
  const createFirstAdmin = useCreateFirstAdmin()
  const [fullName, setFullName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [passwordAgain, setPasswordAgain] = useState("")

  const isEmailInvalid = email.trim().length > 0 && !EMAIL_ADDRESS_PATTERN.test(email.trim())
  const isPasswordTooShort = password.length > 0 && password.length < MINIMUM_PASSWORD_LENGTH
  const doPasswordsDiffer = passwordAgain.length > 0 && password !== passwordAgain
  const canSubmit =
    fullName.trim() !== "" &&
    EMAIL_ADDRESS_PATTERN.test(email.trim()) &&
    password.length >= MINIMUM_PASSWORD_LENGTH &&
    password === passwordAgain &&
    !createFirstAdmin.isPending

  function submitForm(event: React.FormEvent) {
    event.preventDefault()
    createFirstAdmin.mutate(
      { setup_code: setupCode, full_name: fullName.trim(), email: email.trim(), password },
      {
        onSuccess: () => {
          toast.success("Trinity is set up. You are its first admin.")
          router.replace("/")
        },
      }
    )
  }

  if (firstAdminStatus.isPending) {
    return <Skeleton className="h-[30rem] w-full max-w-sm rounded-xl" />
  }

  if (firstAdminStatus.data && !firstAdminStatus.data.is_needed && !createFirstAdmin.isSuccess) {
    return (
      <MessageCard
        icon={<CircleCheckIcon className="size-6 text-muted-foreground" />}
        title="Trinity is already set up"
        description="It has an admin. Log in, or ask an admin to invite you."
        onContinue={() => router.replace("/login")}
      />
    )
  }

  if (setupCode === "") {
    return (
      <MessageCard
        icon={<LinkIcon className="size-6 text-muted-foreground" />}
        title="Use the setup link"
        description="Open the link the install printed at the end. It ends with ?code= and works once."
        onContinue={() => router.replace("/login")}
      />
    )
  }

  return (
    <Card className="w-full max-w-sm">
      <CardHeader className="text-center">
        <div className="mx-auto mb-3">
          <TrinityDots size="large" />
        </div>
        <CardTitle className="text-2xl font-bold tracking-[-0.025em]">Set up Trinity</CardTitle>
        <CardDescription>
          Create the first admin account. You can then approve everyone else from the portal.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submitForm} className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label htmlFor="first-admin-full-name">Full name</Label>
            <Input
              id="first-admin-full-name"
              value={fullName}
              onChange={(event) => setFullName(event.target.value)}
              autoComplete="name"
              maxLength={200}
              autoFocus
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="first-admin-email">Work email</Label>
            <Input
              id="first-admin-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="email"
              aria-invalid={isEmailInvalid}
            />
            {isEmailInvalid ? <p className="text-xs text-destructive">Enter a full email address.</p> : null}
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="first-admin-password">Password</Label>
            <Input
              id="first-admin-password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="new-password"
              aria-invalid={isPasswordTooShort}
              maxLength={72}
            />
            {isPasswordTooShort ? (
              <p className="text-xs text-destructive">At least {MINIMUM_PASSWORD_LENGTH} characters.</p>
            ) : (
              <p className="text-xs text-muted-foreground">At least {MINIMUM_PASSWORD_LENGTH} characters.</p>
            )}
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="first-admin-password-again">Type the password again</Label>
            <Input
              id="first-admin-password-again"
              type="password"
              value={passwordAgain}
              onChange={(event) => setPasswordAgain(event.target.value)}
              autoComplete="new-password"
              aria-invalid={doPasswordsDiffer}
              maxLength={72}
            />
            {doPasswordsDiffer ? <p className="text-xs text-destructive">The passwords do not match.</p> : null}
          </div>
          {createFirstAdmin.error ? (
            <p role="alert" className="text-sm text-destructive">
              {createFirstAdmin.error.message}
            </p>
          ) : null}
          <Button type="submit" disabled={!canSubmit}>
            {createFirstAdmin.isPending ? "Setting up…" : "Create admin and continue"}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

type MessageCardProps = {
  icon: React.ReactNode
  title: string
  description: string
  onContinue: () => void
}

function MessageCard({ icon, title, description, onContinue }: MessageCardProps) {
  return (
    <Card className="w-full max-w-sm text-center">
      <CardHeader>
        <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-muted">{icon}</div>
        <CardTitle className="text-xl">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <Button variant="outline" onClick={onContinue}>
          Go to log in
        </Button>
      </CardContent>
    </Card>
  )
}
