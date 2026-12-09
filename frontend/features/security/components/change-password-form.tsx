"use client"

import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

import { useChangePassword } from "../security-hooks"

const MINIMUM_PASSWORD_LENGTH = 8

export function ChangePasswordForm() {
  const [newPassword, setNewPassword] = useState("")
  const [newPasswordAgain, setNewPasswordAgain] = useState("")
  const changePassword = useChangePassword()

  const isTooShort = newPassword.length > 0 && newPassword.length < MINIMUM_PASSWORD_LENGTH
  const doNotMatch = newPasswordAgain.length > 0 && newPassword !== newPasswordAgain
  const canSubmit = newPassword.length >= MINIMUM_PASSWORD_LENGTH && newPassword === newPasswordAgain

  function submitNewPassword(event: React.FormEvent) {
    event.preventDefault()
    changePassword.mutate(newPassword, {
      onSuccess: () => {
        toast.success("Your password was changed.")
        setNewPassword("")
        setNewPasswordAgain("")
      },
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <Card>
      <form onSubmit={submitNewPassword} className="flex flex-col gap-6">
        <CardHeader>
          <CardTitle>Password</CardTitle>
          <CardDescription>Use at least {MINIMUM_PASSWORD_LENGTH} characters.</CardDescription>
        </CardHeader>
        <CardContent className="flex max-w-xl flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label htmlFor="new-password">New password</Label>
            <Input
              id="new-password"
              type="password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              autoComplete="new-password"
              aria-invalid={isTooShort}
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
              value={newPasswordAgain}
              onChange={(event) => setNewPasswordAgain(event.target.value)}
              autoComplete="new-password"
              aria-invalid={doNotMatch}
            />
            {doNotMatch ? <p className="text-xs text-destructive">The passwords do not match.</p> : null}
          </div>
        </CardContent>
        <CardFooter>
          <Button type="submit" disabled={!canSubmit || changePassword.isPending}>
            {changePassword.isPending ? "Saving…" : "Change password"}
          </Button>
        </CardFooter>
      </form>
    </Card>
  )
}
