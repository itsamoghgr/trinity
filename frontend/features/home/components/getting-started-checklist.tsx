"use client"

import Link from "next/link"
import { CheckIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { cn } from "@/lib/utils"

import { useGettingStartedSteps } from "../home-hooks"

/** Shown to new people until all three steps are done. */
export function GettingStartedChecklist() {
  const steps = useGettingStartedSteps()
  if (!steps || steps.every((step) => step.isDone)) {
    return null
  }
  const nextStepIndex = steps.findIndex((step) => !step.isDone)
  const doneCount = steps.filter((step) => step.isDone).length

  return (
    <Card>
      <CardHeader>
        <CardTitle>Getting started</CardTitle>
        <CardDescription>
          {doneCount} of {steps.length} done
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ol className="flex flex-col gap-3">
          {steps.map((step, index) => (
            <li
              key={step.title}
              className={cn(
                "flex items-center gap-4 rounded-lg border p-3",
                index === nextStepIndex && "border-primary/40 bg-primary/5"
              )}
            >
              <span
                className={cn(
                  "flex size-7 shrink-0 items-center justify-center rounded-full border text-xs font-semibold",
                  step.isDone && "border-transparent bg-emerald-500 text-white"
                )}
              >
                {step.isDone ? <CheckIcon className="size-4" /> : index + 1}
              </span>
              <div className="flex min-w-0 flex-1 flex-col">
                <span className={cn("font-medium", step.isDone && "text-muted-foreground line-through")}>
                  {step.title}
                </span>
                <span className="text-xs text-muted-foreground">{step.description}</span>
              </div>
              {index === nextStepIndex ? (
                <Button asChild size="sm">
                  <Link href={step.link.href}>{step.link.label}</Link>
                </Button>
              ) : null}
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}
