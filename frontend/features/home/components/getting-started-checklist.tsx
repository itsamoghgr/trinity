"use client"

import Link from "next/link"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

import { useGettingStartedSteps } from "../home-hooks"

/** One thin strip for new people until all three steps are done: a dot per step, and the next one to do. */
export function GettingStartedChecklist() {
  const steps = useGettingStartedSteps()
  if (!steps || steps.every((step) => step.isDone)) {
    return null
  }
  const nextStep = steps.find((step) => !step.isDone)!
  const doneCount = steps.filter((step) => step.isDone).length

  return (
    <section
      aria-label="Getting started"
      className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl border border-primary/25 bg-primary/5 px-4 py-2.5"
    >
      <ol className="flex items-center gap-1.5" aria-label={`${doneCount} of ${steps.length} steps done`}>
        {steps.map((step) => (
          <li
            key={step.title}
            title={step.title}
            className={cn(
              "h-1.5 w-6 rounded-full",
              step.isDone ? "bg-primary" : step === nextStep ? "bg-primary/35" : "bg-muted-foreground/25"
            )}
          />
        ))}
      </ol>
      <p className="min-w-0 flex-1 text-sm">
        <span className="text-muted-foreground tabular-nums">
          Getting started, {doneCount} of {steps.length} done. Next:
        </span>{" "}
        <span className="font-medium">{nextStep.title}</span>
        <span className="hidden text-muted-foreground md:inline">. {nextStep.description}</span>
      </p>
      <Button asChild size="sm">
        <Link href={nextStep.link.href}>{nextStep.link.label}</Link>
      </Button>
    </section>
  )
}
