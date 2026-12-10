"use client"

import { useState } from "react"
import { CircleAlertIcon, PowerIcon, PowerOffIcon, RotateCwIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { useHasPermission } from "@/features/profile/profile-hooks"
import { cn } from "@/lib/utils"

import { useRestartInferenceEngine, useUpdateNode } from "../node-hooks"
import type { Node } from "../node-types"
import { hasStoppedReporting } from "./node-row"

type Tone = "running" | "waiting" | "off" | "problem"

const TONE_COLORS: Record<Tone, string> = {
  running: "text-emerald-700 dark:text-emerald-400",
  waiting: "text-amber-700 dark:text-amber-400",
  off: "text-muted-foreground",
  problem: "text-destructive",
}

/** What exo is doing on this Mac, said in one line, and in which colour. */
function describeEngine(node: Node): { tone: Tone; headline: string; explanation: string } {
  const { state, version } = node.inference_engine
  const versionText = version ? `exo ${version}` : "exo"

  if (state === null) {
    return {
      tone: node.runs_language_models ? "problem" : "off",
      headline: "Not reported",
      explanation:
        "This Mac's node-agent does not report on exo yet. Run setup/update.sh on the Mac to bring it up to date.",
    }
  }
  if (state === "not_installed") {
    return {
      tone: node.runs_language_models ? "problem" : "off",
      headline: "exo is not installed",
      explanation: "Run setup/setup-mac.sh node on this Mac to install it.",
    }
  }
  if (!node.runs_language_models) {
    return state === "off"
      ? {
          tone: "off",
          headline: "Off",
          explanation: "No models run here. All of the memory not kept for macOS is for instances.",
        }
      : {
          tone: "waiting",
          headline: "Stopping",
          explanation: "exo stops with the Mac's next report, within 30 seconds.",
        }
  }
  if (state === "running") {
    return {
      tone: "running",
      headline: "Running",
      explanation: `${versionText} runs models here. Models and instances share the memory: first come, first served.`,
    }
  }
  if (state === "failed") {
    return { tone: "problem", headline: "exo does not answer", explanation: "" }
  }
  return {
    tone: "waiting",
    headline: "Starting",
    explanation:
      state === "off"
        ? "exo starts with the Mac's next report, within 30 seconds."
        : `${versionText} is starting. A big cluster can take a minute or two.`,
  }
}

/**
 * Whether this Mac runs language models, and how exo is doing. People with nodes.manage switch it on or
 * off and restart exo; the Mac's node-agent follows within 30 seconds.
 */
export function NodeLanguageModelsCard({ node }: { node: Node }) {
  const canManageNodes = useHasPermission("nodes.manage")
  const updateNode = useUpdateNode()
  const restartInferenceEngine = useRestartInferenceEngine()
  const [isSwitchOffOpen, setIsSwitchOffOpen] = useState(false)
  const [isRestartOpen, setIsRestartOpen] = useState(false)

  const isReporting = !hasStoppedReporting(node)
  const engine = describeEngine(node)
  const problem = node.inference_engine.problem
  const canRestart = node.runs_language_models && isReporting && node.inference_engine.state !== "not_installed"

  function switchLanguageModels(runsLanguageModels: boolean) {
    updateNode.mutate(
      { nodeId: node.id, changes: { runs_language_models: runsLanguageModels } },
      {
        onSuccess: () =>
          toast.success(
            runsLanguageModels
              ? `Language models switched on. exo starts on ${node.name} within 30 seconds.`
              : `Language models switched off. exo stops on ${node.name} within 30 seconds.`
          ),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  function restart() {
    restartInferenceEngine.mutate(node.id, {
      onSuccess: () => toast.success(`Restarting exo on ${node.name}.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Language models</CardTitle>
        <CardDescription>
          {node.runs_language_models
            ? "This Mac runs models from the model library, alone or together with other Macs."
            : "Switched off: this Mac runs no models."}
        </CardDescription>
        {canManageNodes ? (
          <CardAction>
            {node.runs_language_models ? (
              <Button
                variant="outline"
                size="sm"
                disabled={updateNode.isPending}
                onClick={() => setIsSwitchOffOpen(true)}
              >
                <PowerOffIcon /> Switch off
              </Button>
            ) : (
              <Button size="sm" disabled={updateNode.isPending} onClick={() => switchLanguageModels(true)}>
                <PowerIcon /> Switch on
              </Button>
            )}
          </CardAction>
        ) : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex items-start gap-3" role="status">
          <span
            aria-hidden
            className={cn(
              "mt-1.5 size-2.5 shrink-0 rounded-full bg-current",
              TONE_COLORS[engine.tone],
              engine.tone === "waiting" && "motion-safe:animate-pulse"
            )}
          />
          <div className="flex min-w-0 flex-col gap-0.5">
            <p className={cn("text-base font-semibold", TONE_COLORS[engine.tone])}>{engine.headline}</p>
            {engine.explanation ? <p className="text-sm text-muted-foreground">{engine.explanation}</p> : null}
          </div>
        </div>
        {problem && node.runs_language_models ? (
          <div className="flex items-start gap-2 rounded-lg bg-destructive/10 p-3 text-sm text-destructive">
            <CircleAlertIcon className="mt-0.5 size-4 shrink-0" />
            <p className="break-words">{problem}</p>
          </div>
        ) : null}
        {!isReporting ? (
          <p className="text-sm text-muted-foreground">
            The Mac is not reporting, so this is how exo was at its last report.
          </p>
        ) : null}
        {canManageNodes && node.runs_language_models ? (
          <div>
            <Button
              variant="outline"
              size="sm"
              disabled={!canRestart || restartInferenceEngine.isPending}
              onClick={() => setIsRestartOpen(true)}
            >
              <RotateCwIcon /> Restart exo
            </Button>
          </div>
        ) : null}
      </CardContent>
      <ConfirmDialog
        open={isSwitchOffOpen}
        onOpenChange={setIsSwitchOffOpen}
        title={`Switch off language models on ${node.name}?`}
        description="exo stops within 30 seconds. Every model loaded on this Mac is unloaded, and models spread across several Macs stop on the others too. Downloaded models stay on its disk."
        confirmLabel="Switch off"
        onConfirm={() => switchLanguageModels(false)}
        isDestructive
      />
      <ConfirmDialog
        open={isRestartOpen}
        onOpenChange={setIsRestartOpen}
        title={`Restart exo on ${node.name}?`}
        description="Every model loaded on this Mac is unloaded, and models spread across several Macs stop on the others too. They load again on their next request."
        confirmLabel="Restart exo"
        onConfirm={restart}
        isDestructive
      />
    </Card>
  )
}
