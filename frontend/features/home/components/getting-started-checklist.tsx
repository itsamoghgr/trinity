"use client"

import Link from "next/link"
import { CheckIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { cn } from "@/lib/utils"

import { useGettingStartedSteps } from "../home-hooks"

/** A small box for new people until all three steps are done: how far they are, and the next step. */
export function GettingStartedChecklist() {
  const steps = useGettingStartedSteps()
  if (!steps || steps.every((step) => step.isDone)) {
    return null
  }
  const nextStep = steps.find((step) => !step.isDone)!
  const doneCount = steps.filter((step) => step.isDone).length

  return (
    <Card className="gap-4">
      <CardHeader>
        <CardTitle>Getting started</CardTitle>
        <CardDescription>
          {doneCount} of {steps.length} done
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <Progress value={(doneCount / steps.length) * 100} aria-label={`${doneCount} of ${steps.length} steps done`} />
        <ol className="flex flex-col gap-1.5 text-sm">
          {steps.map((step, index) => (
            <li key={step.title} className="flex items-center gap-2">
              <span
                className={cn(
                  "flex size-4.5 shrink-0 items-center justify-center rounded-full border text-[10px] font-semibold",
                  step.isDone && "border-transparent bg-running text-white",
                  step === nextStep && "border-primary text-primary"
                )}
              >
                {step.isDone ? <CheckIcon className="size-3" /> : index + 1}
              </span>
              <span className={cn(step.isDone && "text-muted-foreground line-through", step === nextStep && "font-medium")}>
                {step.title}
              </span>
            </li>
          ))}
        </ol>
        <div className="flex flex-col gap-3 rounded-lg bg-primary/5 p-3">
          <p className="text-xs text-muted-foreground">{nextStep.description}</p>
          <Button asChild size="sm" className="self-start">
            <Link href={nextStep.link.href}>{nextStep.link.label}</Link>
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}
