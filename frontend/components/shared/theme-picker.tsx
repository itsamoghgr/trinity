"use client"

import { useSyncExternalStore } from "react"
import { MonitorIcon, MoonIcon, SunIcon, type LucideIcon } from "lucide-react"
import { useTheme } from "next-themes"

import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"

const THEME_CHOICES: { value: string; label: string; icon: LucideIcon }[] = [
  { value: "light", label: "Light", icon: SunIcon },
  { value: "dark", label: "Dark", icon: MoonIcon },
  { value: "system", label: "Same as my computer", icon: MonitorIcon },
]

function subscribeToNothing() {
  return () => {}
}

export function ThemePicker() {
  const { theme, setTheme } = useTheme()
  // The saved theme is only known in the browser; wait for it so the right choice is ticked.
  const isInBrowser = useSyncExternalStore(
    subscribeToNothing,
    () => true,
    () => false
  )

  return (
    <RadioGroup
      value={isInBrowser ? theme : undefined}
      onValueChange={setTheme}
      className="grid gap-3 sm:grid-cols-3"
      aria-label="Theme"
    >
      {THEME_CHOICES.map((choice) => (
        <Label
          key={choice.value}
          htmlFor={`theme-${choice.value}`}
          className="flex cursor-pointer flex-col items-center gap-3 rounded-lg border p-4 has-data-[state=checked]:border-primary has-data-[state=checked]:bg-primary/5"
        >
          <choice.icon className="size-6" />
          <span className="flex items-center gap-2">
            <RadioGroupItem id={`theme-${choice.value}`} value={choice.value} />
            {choice.label}
          </span>
        </Label>
      ))}
    </RadioGroup>
  )
}
