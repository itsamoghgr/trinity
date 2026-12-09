"use client"

import { useState } from "react"
import { ShieldCheckIcon, ShieldOffIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { CopyButton } from "@/components/shared/copy-button"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"

import {
  useConfirmAuthenticatorSetup,
  useStartAuthenticatorSetup,
  useTurnOffTwoFactor,
  useTwoFactorStatus,
} from "../security-hooks"
import type { AuthenticatorSetup } from "../security-types"

const CODE_LENGTH = 6

export function TwoFactorSettings() {
  const { data: twoFactorStatus, isPending } = useTwoFactorStatus()
  const startSetup = useStartAuthenticatorSetup()
  const turnOffTwoFactor = useTurnOffTwoFactor()
  const [setup, setSetup] = useState<AuthenticatorSetup | null>(null)
  const [isTurnOffConfirmOpen, setIsTurnOffConfirmOpen] = useState(false)

  if (isPending || !twoFactorStatus) {
    return <Skeleton className="h-40 w-full rounded-xl" />
  }

  function beginSetup() {
    startSetup.mutate(undefined, { onSuccess: setSetup, onError: (error) => toast.error(error.message) })
  }

  function confirmTurnOff() {
    if (!twoFactorStatus?.factorId) {
      return
    }
    turnOffTwoFactor.mutate(twoFactorStatus.factorId, {
      onSuccess: () => toast.success("Two-factor authentication is off."),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Two-factor authentication
          {twoFactorStatus.isEnabled ? (
            <Badge variant="secondary" className="bg-emerald-500/15 text-emerald-700 dark:text-emerald-400">
              On
            </Badge>
          ) : (
            <Badge variant="outline">Off</Badge>
          )}
        </CardTitle>
        <CardDescription>
          After your password, Trinity also asks for a code from an authenticator app on your phone (for example
          Google Authenticator, Microsoft Authenticator or 1Password).
        </CardDescription>
        {setup === null ? (
          <CardAction>
            {twoFactorStatus.isEnabled ? (
              <Button variant="outline" onClick={() => setIsTurnOffConfirmOpen(true)} disabled={turnOffTwoFactor.isPending}>
                <ShieldOffIcon /> Turn off
              </Button>
            ) : (
              <Button onClick={beginSetup} disabled={startSetup.isPending}>
                <ShieldCheckIcon /> {startSetup.isPending ? "Preparing…" : "Turn on"}
              </Button>
            )}
          </CardAction>
        ) : null}
      </CardHeader>
      {setup !== null ? (
        <CardContent>
          <AuthenticatorSetupSteps
            setup={setup}
            onFinished={() => setSetup(null)}
          />
        </CardContent>
      ) : null}
      <ConfirmDialog
        open={isTurnOffConfirmOpen}
        onOpenChange={setIsTurnOffConfirmOpen}
        title="Turn off two-factor authentication?"
        description="Your account will be protected by your password only."
        confirmLabel="Turn off"
        onConfirm={confirmTurnOff}
        isDestructive
      />
    </Card>
  )
}

type AuthenticatorSetupStepsProps = {
  setup: AuthenticatorSetup
  onFinished: () => void
}

function AuthenticatorSetupSteps({ setup, onFinished }: AuthenticatorSetupStepsProps) {
  const [code, setCode] = useState("")
  const confirmSetup = useConfirmAuthenticatorSetup()

  function submitCode(event: React.FormEvent) {
    event.preventDefault()
    confirmSetup.mutate(
      { factorId: setup.factorId, code },
      {
        onSuccess: () => {
          toast.success("Two-factor authentication is on.")
          onFinished()
        },
      }
    )
  }

  return (
    <form onSubmit={submitCode} className="flex flex-col gap-5 rounded-lg border p-4">
      <ol className="flex flex-col gap-4 text-sm">
        <li className="flex flex-col gap-3">
          <span>
            <strong>1.</strong> Scan this QR code with your authenticator app.
          </span>
          {/* The QR code is an SVG made by Supabase Auth; a plain img shows it without extra setup. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={setup.qrCodeImage} alt="QR code for your authenticator app" className="size-44 rounded-lg bg-white p-2" />
          <div className="flex flex-col gap-1">
            <span className="text-xs text-muted-foreground">Cannot scan? Type this key into the app instead:</span>
            <div className="flex w-fit items-center gap-1 rounded-lg bg-muted/60 py-1 pr-1 pl-3">
              <code className="font-mono text-xs break-all">{setup.secret}</code>
              <CopyButton text={setup.secret} label="setup key" />
            </div>
          </div>
        </li>
        <li className="flex flex-col gap-2">
          <Label htmlFor="setup-code">
            <span>
              <strong>2.</strong> Type the {CODE_LENGTH}-digit code the app shows.
            </span>
          </Label>
          <Input
            id="setup-code"
            value={code}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, CODE_LENGTH))}
            inputMode="numeric"
            autoComplete="one-time-code"
            placeholder="123456"
            className="max-w-44 text-center font-mono tracking-[0.4em]"
          />
        </li>
      </ol>
      {confirmSetup.error ? (
        <p role="alert" className="text-sm text-destructive">
          {confirmSetup.error.message}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button type="submit" disabled={code.length !== CODE_LENGTH || confirmSetup.isPending}>
          {confirmSetup.isPending ? "Checking…" : "Turn on"}
        </Button>
        <Button type="button" variant="ghost" onClick={onFinished}>
          Cancel
        </Button>
      </div>
    </form>
  )
}
