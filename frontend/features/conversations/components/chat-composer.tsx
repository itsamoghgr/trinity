"use client"

import { useRef, useState } from "react"
import { ArrowUpIcon, SquareIcon } from "lucide-react"

import { Button } from "@/components/ui/button"

/** As long as the backend takes. */
const LONGEST_MESSAGE = 100_000

type ChatComposerProps = {
  /** Sends the message; the box is cleared at once. */
  onSend: (content: string) => void
  /** An answer is coming in: the button stops it instead. */
  isAnswering: boolean
  onStop: () => void
  /** Why nothing can be sent now, for example no model chosen; null when it can. */
  blockedReason: string | null
  /** Left of the send button: the model picker. */
  children?: React.ReactNode
}

/** Enter sends, Shift+Enter starts a new line. The box grows with the text up to a third of the screen. */
export function ChatComposer({ onSend, isAnswering, onStop, blockedReason, children }: ChatComposerProps) {
  const [content, setContent] = useState("")
  const textBox = useRef<HTMLTextAreaElement>(null)
  const canSend = !isAnswering && blockedReason === null && content.trim().length > 0

  function send() {
    if (!canSend) {
      return
    }
    onSend(content.trim())
    setContent("")
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        send()
      }}
      className="flex flex-col gap-2 rounded-3xl bg-card glass-surface p-2 focus-within:ring-3 focus-within:ring-ring/20"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          textBox.current?.focus()
        }
      }}
    >
      <label htmlFor="chat-message" className="sr-only">
        Message
      </label>
      <textarea
        id="chat-message"
        ref={textBox}
        value={content}
        onChange={(event) => setContent(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault()
            send()
          }
        }}
        placeholder={blockedReason ?? "Write a message"}
        maxLength={LONGEST_MESSAGE}
        rows={1}
        autoFocus
        className="field-sizing-content max-h-[33svh] min-h-11 resize-none bg-transparent px-3 pt-2.5 leading-relaxed outline-none placeholder:text-muted-foreground"
      />
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">{children}</div>
        {isAnswering ? (
          <Button type="button" size="icon" className="rounded-full" onClick={onStop} aria-label="Stop the answer">
            <SquareIcon className="fill-current" />
          </Button>
        ) : (
          <Button type="submit" size="icon" className="rounded-full" disabled={!canSend} aria-label="Send">
            <ArrowUpIcon />
          </Button>
        )}
      </div>
    </form>
  )
}
