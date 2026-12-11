"use client"

import Link from "next/link"
import { MessagesSquareIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { useMyConversations } from "@/features/conversations/conversation-hooks"

import { ToolCard } from "./tool-card"

const CHATS_SHOWN = 3

function describeWhen(isoDate: string): string {
  const date = new Date(isoDate)
  return date.toDateString() === new Date().toDateString()
    ? date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
    : date.toLocaleDateString(undefined, { day: "numeric", month: "short" })
}

/** My latest chats, to carry on with one. */
export function ChatToolCard() {
  const { data: conversations } = useMyConversations()
  const latest = conversations
    ?.toSorted((first, second) => second.updated_at.localeCompare(first.updated_at))
    .slice(0, CHATS_SHOWN)

  return (
    <ToolCard
      title="Chat"
      href="/chat"
      icon={MessagesSquareIcon}
      summary={
        conversations === undefined
          ? undefined
          : conversations.length === 0
            ? "Ask the models on the Macs anything. Your chats are yours alone."
            : `${conversations.length} ${conversations.length === 1 ? "chat" : "chats"}, latest first`
      }
    >
      {latest && latest.length > 0 ? (
        <ul className="flex flex-col divide-y rounded-lg bg-muted/50">
          {latest.map((conversation) => (
            <li key={conversation.id}>
              <Link
                href={`/chat/${conversation.id}`}
                className="flex items-baseline gap-3 px-3 py-2 text-sm hover:text-primary"
              >
                <span className="min-w-0 flex-1 truncate">{conversation.title}</span>
                <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
                  {describeWhen(conversation.updated_at)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <Button asChild size="sm" className="self-start">
          <Link href="/chat">Start a chat</Link>
        </Button>
      )}
    </ToolCard>
  )
}
