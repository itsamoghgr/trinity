"use client"

import { useState } from "react"
import { ShieldCheckIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

import { useVerifySecondFactor } from "../session-hooks"

const CODE_LENGTH = 6

type TwoFactorCodeFormProps = {
  onVerified: () => void
  onCancel: () => void
}

/** The second login step for people who turned on two-factor authentication. */
export function TwoFactorCodeForm({ onVerified, onCancel }: TwoFactorCodeFormProps) {
  const [code, setCode] = useState("")
  const verifySecondFactor = useVerifySecondFactor()

  function submitCode(event: React.FormEvent) {
    event.preventDefault()
    verifySecondFactor.mutate(code, { onSuccess: onVerified })
  }

  return (
    <form onSubmit={submitCode} className="flex flex-col gap-5">
      <div className="flex items-start gap-3 rounded-lg bg-muted/50 p-3 text-sm">
        <ShieldCheckIcon className="mt-0.5 size-4 shrink-0 text-primary" />
        <p>Open your authenticator app and type the {CODE_LENGTH}-digit code for Trinity.</p>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="two-factor-code">Code</Label>
        <Input
          id="two-factor-code"
          value={code}
          onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, CODE_LENGTH))}
          inputMode="numeric"
          autoComplete="one-time-code"
          placeholder="123456"
          autoFocus
          className="text-center font-mono text-lg tracking-[0.5em]"
        />
      </div>
      {verifySecondFactor.error ? (
        <p role="alert" className="text-sm text-destructive">
          {verifySecondFactor.error.message}
        </p>
      ) : null}
      <Button type="submit" disabled={code.length !== CODE_LENGTH || verifySecondFactor.isPending}>
        {verifySecondFactor.isPending ? "Checking…" : "Verify"}
      </Button>
      <Button type="button" variant="ghost" onClick={onCancel}>
        Use a different account
      </Button>
    </form>
  )
}
