"use client"

import { useMyProfile } from "@/features/profile/profile-hooks"

function greetingForTimeOfDay(hour: number): string {
  if (hour < 12) {
    return "Good morning"
  }
  if (hour < 18) {
    return "Good afternoon"
  }
  return "Good evening"
}

export function Greeting() {
  const { data: profile } = useMyProfile()
  const firstName = profile?.full_name.split(" ")[0] ?? ""

  return (
    <div className="flex flex-col gap-1">
      <h1 className="font-heading text-2xl font-semibold tracking-tight" suppressHydrationWarning>
        {greetingForTimeOfDay(new Date().getHours())}
        {firstName ? `, ${firstName}` : ""}
      </h1>
      <p className="text-sm text-muted-foreground">Here is what is happening with your instances.</p>
    </div>
  )
}
