"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"

import { Button } from "@/components/ui/button"
import { TrinityDots } from "@/components/layout/trinity-logo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

import { useNeedsSecondFactor, useSession, useSignIn, useSignOut } from "../session-hooks"
import { TwoFactorCodeForm } from "./two-factor-code-form"

type LoginStep = "password" | "second-factor"

/** Where to go after logging in: the page the person tried to open, but only pages inside the portal. */
function readPageAfterLogin(requestedPage: string | null): string {
  return requestedPage && requestedPage.startsWith("/") && !requestedPage.startsWith("//") ? requestedPage : "/"
}

export function LoginForm() {
  const router = useRouter()
  const searchParameters = useSearchParams()
  const pageAfterLogin = readPageAfterLogin(searchParameters.get("next"))

  const session = useSession()
  const signIn = useSignIn()
  const signOut = useSignOut()
  const checkSecondFactor = useNeedsSecondFactor()
  const [step, setStep] = useState<LoginStep>("password")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")

  // Already logged in: go straight on, unless the 2FA code is still missing.
  const { mutate: checkIfSecondFactorIsNeeded } = checkSecondFactor
  useEffect(() => {
    if (session.status !== "signed-in" || step === "second-factor") {
      return
    }
    checkIfSecondFactorIsNeeded(undefined, {
      onSuccess: (isNeeded) => (isNeeded ? setStep("second-factor") : router.replace(pageAfterLogin)),
    })
  }, [session.status, step, checkIfSecondFactorIsNeeded, router, pageAfterLogin])

  function submitPassword(event: React.FormEvent) {
    event.preventDefault()
    signIn.mutate(
      { email: email.trim(), password },
      { onSuccess: (result) => (result.needsSecondFactor ? setStep("second-factor") : router.replace(pageAfterLogin)) }
    )
  }

  return (
    <Card className="w-full max-w-sm">
      <CardHeader className="text-center">
        <div className="mx-auto mb-3">
          <TrinityDots size="large" />
        </div>
        <CardTitle className="text-2xl font-bold tracking-[-0.025em]">{step === "password" ? "Log in to Trinity" : "Two-factor authentication"}</CardTitle>
        <CardDescription>
          {step === "password" ? "Your team's private cloud on the office Mac Studios." : "One more step to keep your account safe."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {step === "second-factor" ? (
          <TwoFactorCodeForm
            onVerified={() => router.replace(pageAfterLogin)}
            onCancel={() => {
              setStep("password")
              signOut.mutate()
            }}
          />
        ) : (
          <form onSubmit={submitPassword} className="flex flex-col gap-5">
            <div className="flex flex-col gap-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                autoComplete="email"
                required
                autoFocus
              />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                required
              />
            </div>
            {signIn.error ? (
              <p role="alert" className="text-sm text-destructive">
                {signIn.error.message}
              </p>
            ) : null}
            <Button type="submit" disabled={signIn.isPending}>
              {signIn.isPending ? "Logging in…" : "Log in"}
            </Button>
            <div className="flex flex-col gap-1 text-center text-xs text-muted-foreground">
              <p>Forgot your password? Ask an admin for a new link.</p>
              <p>
                No account yet?{" "}
                <Link href="/request-access" className="font-medium text-foreground underline underline-offset-4">
                  Request access
                </Link>
              </p>
            </div>
          </form>
        )}
      </CardContent>
    </Card>
  )
}
