"use client"

import { memo, useState } from "react"
import { ChevronRightIcon } from "lucide-react"
import ReactMarkdown, { type Components } from "react-markdown"
import remarkGfm from "remark-gfm"

import { CopyButton } from "@/components/shared/copy-button"
import { formatDuration } from "@/features/inference/inference-hooks"
import { cn } from "@/lib/utils"

/** Markdown in answers, styled to sit in the portal: no headings bigger than the page's own. */
const MARKDOWN_COMPONENTS: Components = {
  p: ({ children }) => <p className="my-3 first:mt-0 last:mb-0">{children}</p>,
  h1: ({ children }) => <h3 className="mt-5 mb-2 text-base font-semibold first:mt-0">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-5 mb-2 text-base font-semibold first:mt-0">{children}</h3>,
  h3: ({ children }) => <h4 className="mt-4 mb-1.5 font-semibold first:mt-0">{children}</h4>,
  h4: ({ children }) => <h4 className="mt-4 mb-1.5 font-semibold first:mt-0">{children}</h4>,
  ul: ({ children }) => <ul className="my-3 list-disc space-y-1 pl-5 marker:text-primary/70">{children}</ul>,
  ol: ({ children }) => <ol className="my-3 list-decimal space-y-1 pl-5 marker:text-muted-foreground">{children}</ol>,
  a: ({ children, href }) => (
    <a href={href} target="_blank" rel="noreferrer noopener" className="text-primary underline underline-offset-2">
      {children}
    </a>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-3 border-l-2 border-primary/40 pl-4 text-muted-foreground">{children}</blockquote>
  ),
  hr: () => <hr className="my-5 border-border" />,
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto rounded-lg border">
      <table className="w-full text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border-b bg-muted/50 px-3 py-1.5 text-left font-medium">{children}</th>,
  td: ({ children }) => <td className="border-b px-3 py-1.5 align-top last:border-b-0">{children}</td>,
  pre: ({ children }) => <>{children}</>,
  code: ({ className, children }) => {
    const language = /language-([\w-]+)/.exec(className ?? "")?.[1]
    const text = String(children ?? "")
    // Fenced blocks have a language or span lines; the rest is code inside a sentence.
    if (!language && !text.includes("\n")) {
      return <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">{children}</code>
    }
    return (
      <div className="my-3 overflow-hidden rounded-xl border bg-muted/40">
        <div className="flex items-center justify-between border-b py-1 pr-1 pl-3 text-xs text-muted-foreground">
          <span>{language ?? "code"}</span>
          <CopyButton text={text.replace(/\n$/, "")} label="code" />
        </div>
        <pre className="overflow-x-auto p-3 font-mono text-[0.8125rem] leading-relaxed">
          <code>{text.replace(/\n$/, "")}</code>
        </pre>
      </div>
    )
  },
}

type ChatMessageProps = {
  role: "user" | "assistant"
  content: string
  /** The answer is still coming in: a caret blinks at its end. */
  isStreaming?: boolean
  /** The answer was stopped or broke off. */
  isIncomplete?: boolean
  /** Under an answer: how fast it came and how long it was. */
  statistics?: React.ReactNode
  /** What the model thought before answering (models such as Qwen3), folded away above the answer. */
  reasoning?: string | null
  /** The model is still thinking: the thinking shows open, and folds away once the answer starts. */
  isThinking?: boolean
  /** How long it thought, once known. */
  thinkingDurationInMilliseconds?: number | null
}

/** My messages sit on the right in a red-tinted bubble; answers are plain text across the column, with
 * Markdown, so code and tables have room. */
export const ChatMessage = memo(function ChatMessage({
  role,
  content,
  isStreaming = false,
  isIncomplete = false,
  statistics,
  reasoning = null,
  isThinking = false,
  thinkingDurationInMilliseconds = null,
}: ChatMessageProps) {
  if (role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-3xl rounded-br-md bg-primary/10 px-4 py-2.5 whitespace-pre-wrap ring-1 ring-primary/15 dark:bg-primary/15">
          {content}
        </div>
      </div>
    )
  }
  return (
    <div className="group/answer leading-relaxed break-words">
      {reasoning ? (
        <Thinking reasoning={reasoning} isThinking={isThinking} durationInMilliseconds={thinkingDurationInMilliseconds} />
      ) : null}
      {content ? (
        <div className={cn(isStreaming && !isThinking && "streaming-answer")}>
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={MARKDOWN_COMPONENTS}>
            {content}
          </ReactMarkdown>
        </div>
      ) : null}
      <div className="mt-2 flex min-h-7 flex-wrap items-center gap-x-3 gap-y-1">
        {isIncomplete ? <p className="text-xs text-muted-foreground">Stopped before the end.</p> : null}
        {statistics}
        {!isStreaming && content ? (
          <div className="opacity-0 transition-opacity group-hover/answer:opacity-100 focus-within:opacity-100">
            <CopyButton text={content} label="answer" />
          </div>
        ) : null}
      </div>
    </div>
  )
})

/** The model's thinking: open while it thinks, so the wait shows what is happening, then folded away to
 * "Thought for 5.8 s" once the answer starts. Whoever opens or closes it by hand keeps it that way. */
function Thinking({
  reasoning,
  isThinking,
  durationInMilliseconds,
}: {
  reasoning: string
  isThinking: boolean
  durationInMilliseconds: number | null
}) {
  const [openedByHand, setOpenedByHand] = useState<boolean | null>(null)
  const isOpen = openedByHand ?? isThinking

  return (
    <details
      open={isOpen}
      onToggle={(event) => {
        // Also fires when isThinking changes the open attribute: only a change by hand is kept.
        if (event.currentTarget.open !== isOpen) {
          setOpenedByHand(event.currentTarget.open)
        }
      }}
      className="group/thinking mb-3"
    >
      <summary className="flex w-fit cursor-pointer list-none items-center gap-1.5 rounded-md text-sm text-muted-foreground select-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none [&::-webkit-details-marker]:hidden">
        <ChevronRightIcon className="size-3.5 transition-transform group-open/thinking:rotate-90" aria-hidden />
        {isThinking ? (
          <span className="flex items-center gap-2">
            Thinking
            <span className="size-1.5 animate-pulse rounded-full bg-primary" aria-hidden />
          </span>
        ) : durationInMilliseconds !== null ? (
          `Thought for ${formatDuration(durationInMilliseconds)}`
        ) : (
          "Thought first"
        )}
      </summary>
      <div className="mt-2 max-h-72 overflow-y-auto border-l-2 border-primary/25 pl-3 text-sm leading-relaxed whitespace-pre-wrap text-muted-foreground">
        {reasoning}
      </div>
    </details>
  )
}
