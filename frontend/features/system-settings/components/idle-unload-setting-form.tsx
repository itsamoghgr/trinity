"use client"

import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"

import { useSystemSettings, useUpdateSystemSettings } from "../system-settings-hooks"

type TimeUnit = "minutes" | "hours" | "days"

const MINUTES_IN_UNIT: Record<TimeUnit, number> = {
  minutes: 1,
  hours: 60,
  days: 24 * 60,
}
const ONE_YEAR_IN_MINUTES = 365 * 24 * 60
const DEFAULT_AMOUNT_AND_UNIT = { amount: 4, unit: "days" as TimeUnit }

/** The largest unit the minutes fit in exactly: 5760 minutes is shown as 4 days, 90 minutes as 90 minutes. */
function toAmountAndUnit(minutes: number): { amount: number; unit: TimeUnit } {
  if (minutes % MINUTES_IN_UNIT.days === 0) return { amount: minutes / MINUTES_IN_UNIT.days, unit: "days" }
  if (minutes % MINUTES_IN_UNIT.hours === 0) return { amount: minutes / MINUTES_IN_UNIT.hours, unit: "hours" }
  return { amount: minutes, unit: "minutes" }
}

export function IdleUnloadSettingForm() {
  const { data: systemSettings, isPending } = useSystemSettings()

  if (isPending || !systemSettings) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  const savedMinutes = systemSettings.language_model_idle_unload_minutes
  // The key resets the form when the saved value changes.
  return <IdleUnloadSettingFields key={String(savedMinutes)} savedMinutes={savedMinutes} />
}

function IdleUnloadSettingFields({ savedMinutes }: { savedMinutes: number | null }) {
  const savedAmountAndUnit = savedMinutes === null ? DEFAULT_AMOUNT_AND_UNIT : toAmountAndUnit(savedMinutes)
  const [isNever, setIsNever] = useState(savedMinutes === null)
  const [amountText, setAmountText] = useState(String(savedAmountAndUnit.amount))
  const [unit, setUnit] = useState<TimeUnit>(savedAmountAndUnit.unit)
  const updateSystemSettings = useUpdateSystemSettings()

  const amount = Number(amountText)
  const newMinutes = isNever ? null : amount * MINUTES_IN_UNIT[unit]
  const isValid =
    isNever || (Number.isInteger(amount) && amount > 0 && newMinutes !== null && newMinutes <= ONE_YEAR_IN_MINUTES)
  const hasChanges = newMinutes !== savedMinutes

  function save(event: React.FormEvent) {
    event.preventDefault()
    updateSystemSettings.mutate(
      { language_model_idle_unload_minutes: newMinutes },
      {
        onSuccess: () => toast.success("Saved. Idle models follow the new time from now on."),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  return (
    <Card>
      <form onSubmit={save} className="flex flex-col gap-6">
        <CardHeader>
          <CardTitle>Idle language models</CardTitle>
          <CardDescription>
            A loaded model holds a large part of a Mac&apos;s memory, which instances cannot use meanwhile. Trinity
            unloads a model nobody has used for this long, and loads it again on the next request.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex max-w-xl flex-col gap-4">
          <RadioGroup
            value={isNever ? "never" : "after"}
            onValueChange={(value) => setIsNever(value === "never")}
            className="grid gap-3"
          >
            <div className="flex flex-wrap items-center gap-3">
              <Label htmlFor="idle-unload-after" className="flex items-center gap-3 font-normal">
                <RadioGroupItem id="idle-unload-after" value="after" />
                Unload after
              </Label>
              <Input
                aria-label="How long"
                type="number"
                inputMode="numeric"
                min={1}
                step={1}
                className="w-24"
                value={amountText}
                disabled={isNever}
                aria-invalid={!isValid}
                onChange={(event) => setAmountText(event.target.value)}
              />
              <Select value={unit} onValueChange={(value) => setUnit(value as TimeUnit)} disabled={isNever}>
                <SelectTrigger className="w-32" aria-label="Unit">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="minutes">minutes</SelectItem>
                  <SelectItem value="hours">hours</SelectItem>
                  <SelectItem value="days">days</SelectItem>
                </SelectContent>
              </Select>
              <span className="text-sm text-muted-foreground">without requests</span>
            </div>
            <Label htmlFor="idle-unload-never" className="flex items-center gap-3 font-normal">
              <RadioGroupItem id="idle-unload-never" value="never" />
              Never: models stay loaded until someone unloads them
            </Label>
          </RadioGroup>
          {!isValid ? <p className="text-sm text-destructive">Enter a whole number, at most one year.</p> : null}
        </CardContent>
        <CardFooter>
          <Button type="submit" disabled={!hasChanges || !isValid || updateSystemSettings.isPending}>
            {updateSystemSettings.isPending ? "Saving…" : "Save"}
          </Button>
        </CardFooter>
      </form>
    </Card>
  )
}
