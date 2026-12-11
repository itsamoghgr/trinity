"use client"

import { useEffect, useState } from "react"

import {
  formatDuration,
  formatTokenCount,
  formatTokensPerSecond,
} from "@/features/inference/inference-hooks"
import { formatContextLength } from "@/features/language-models/language-model-hooks"
import { cn } from "@/lib/utils"

import type { ConversationMessage, StreamingAnswer } from "../conversation-types"

const MILLISECONDS_IN_A_SECOND = 1000
/** Past this share of the model's context, the figure turns red: the chat is close to as long as it can be. */
const NEARLY_FULL_CONTEXT = 0.8

type Figure = { key: string; text: string; title: string; isWarning?: boolean }

/** Under a saved answer: how fast it came, how long it was, and how much of the model's context the chat
 * now takes. Nothing for answers saved before they were measured. */
export function SavedAnswerStatistics({
  message,
  contextLength,
}: {
  message: ConversationMessage
  /** The model's longest conversation, in tokens; null when not known. */
  contextLength: number | null
}) {
  const figures: Figure[] = []
  if (message.tokens_per_second !== null) {
    figures.push({
      key: "speed",
      text: `${formatTokensPerSecond(message.tokens_per_second)} tokens/s`,
      title: "Answer tokens per second, after the first one",
    })
  }
  if (message.time_to_first_token_in_milliseconds !== null) {
    figures.push({
      key: "first-token",
      text: `${formatDuration(message.time_to_first_token_in_milliseconds)} to first token`,
      title: "From sending the message to the first piece of the answer, loading the model included",
    })
  }
  if (message.completion_tokens !== null) {
    figures.push({
      key: "tokens",
      text: `${message.completion_tokens.toLocaleString()} tokens`,
      title: "Tokens in this answer",
    })
  }
  if (message.duration_in_milliseconds !== null) {
    figures.push({
      key: "duration",
      text: `${formatDuration(message.duration_in_milliseconds)} in all`,
      title: "From sending the message to the end of the answer",
    })
  }
  if (message.prompt_tokens !== null && message.completion_tokens !== null && contextLength) {
    const used = message.prompt_tokens + message.completion_tokens
    figures.push({
      key: "context",
      text: `${formatTokenCount(used)} of ${formatContextLength(contextLength)} context`,
      title: "How much of the longest conversation this model takes the chat now fills",
      isWarning: used / contextLength >= NEARLY_FULL_CONTEXT,
    })
  }
  return <Figures figures={figures} />
}

/** Under an answer while it streams: counting up live. Exo sends about one token per piece, so the figures
 * are close; the exact ones replace them when the answer is saved. */
export function StreamingAnswerStatistics({ answer }: { answer: StreamingAnswer }) {
  const currentTime = useCurrentTime(answer.phase === "streaming")
  if (answer.phase !== "streaming" || answer.firstPieceAt === null) {
    return null
  }
  const writingSeconds = (currentTime - answer.firstPieceAt) / MILLISECONDS_IN_A_SECOND
  const figures: Figure[] = [
    {
      key: "first-token",
      text: `${formatDuration(answer.firstPieceAt - answer.sentAt)} to first token`,
      title: "From sending the message to the first piece of the answer, loading the model included",
    },
    { key: "tokens", text: `About ${answer.pieceCount} tokens`, title: "Tokens so far" },
  ]
  if (writingSeconds >= 1 && answer.pieceCount > 1) {
    figures.unshift({
      key: "speed",
      text: `${formatTokensPerSecond((answer.pieceCount - 1) / writingSeconds)} tokens/s`,
      title: "Answer tokens per second so far",
    })
  }
  return <Figures figures={figures} isLive />
}

function Figures({ figures, isLive = false }: { figures: Figure[]; isLive?: boolean }) {
  if (figures.length === 0) {
    return null
  }
  return (
    <ul
      className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground tabular-nums"
      aria-label={isLive ? "This answer so far" : "About this answer"}
    >
      {figures.map((figure) => (
        <li key={figure.key} title={figure.title} className={cn(figure.isWarning && "text-destructive")}>
          {figure.text}
        </li>
      ))}
    </ul>
  )
}

/** performance.now(), updated four times a second while running, so the live speed moves even between pieces. */
function useCurrentTime(isRunning: boolean): number {
  const [currentTime, setCurrentTime] = useState(() => performance.now())
  useEffect(() => {
    if (!isRunning) {
      return
    }
    const timer = window.setInterval(() => setCurrentTime(performance.now()), MILLISECONDS_IN_A_SECOND / 4)
    return () => window.clearInterval(timer)
  }, [isRunning])
  return currentTime
}
