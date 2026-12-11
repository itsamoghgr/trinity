"use client"

import { useState } from "react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { MoreHorizontalIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

import {
  useDeleteConversation,
  useMyConversations,
  useStreamingAnswer,
  useUpdateConversation,
} from "../conversation-hooks"
import type { ConversationSummary } from "../conversation-types"

const DAY_IN_MILLISECONDS = 24 * 60 * 60 * 1000

/** Today, Yesterday, This week, Earlier: by when each chat was last used. */
function groupByAge(conversations: ConversationSummary[]): { label: string; conversations: ConversationSummary[] }[] {
  const startOfToday = new Date()
  startOfToday.setHours(0, 0, 0, 0)
  const groups = [
    { label: "Today", from: startOfToday.getTime() },
    { label: "Yesterday", from: startOfToday.getTime() - DAY_IN_MILLISECONDS },
    { label: "This week", from: startOfToday.getTime() - 7 * DAY_IN_MILLISECONDS },
    { label: "Earlier", from: -Infinity },
  ].map((group) => ({ ...group, conversations: [] as ConversationSummary[] }))
  for (const conversation of conversations) {
    const usedAt = new Date(conversation.updated_at).getTime()
    groups.find((group) => usedAt >= group.from)?.conversations.push(conversation)
  }
  return groups.filter((group) => group.conversations.length > 0)
}

/** My chats, latest first, with New chat, and Rename and Delete on each. */
export function ConversationList({ className }: { className?: string }) {
  const { data: conversations, error } = useMyConversations()

  return (
    <nav
      aria-label="Chats"
      className={cn("flex min-h-0 flex-col gap-3 rounded-3xl bg-card glass-surface p-3", className)}
    >
      <Button asChild variant="outline" className="justify-start rounded-2xl">
        <Link href="/chat">
          <PlusIcon /> New chat
        </Link>
      </Button>
      <div className="-mx-1 min-h-0 flex-1 overflow-y-auto px-1">
        {error ? (
          <p className="p-2 text-sm text-destructive">{error.message}</p>
        ) : !conversations ? (
          <div className="flex flex-col gap-2 p-1">
            <Skeleton className="h-8" />
            <Skeleton className="h-8" />
            <Skeleton className="h-8" />
          </div>
        ) : conversations.length === 0 ? (
          <p className="p-2 text-sm text-muted-foreground">Your chats are kept here until you delete them.</p>
        ) : (
          groupByAge(conversations).map((group) => (
            <section key={group.label} className="mb-3">
              <h2 className="px-2 pt-1 pb-1 text-xs font-medium text-muted-foreground">{group.label}</h2>
              <ul className="flex flex-col gap-0.5">
                {group.conversations.map((conversation) => (
                  <ConversationRow key={conversation.id} conversation={conversation} />
                ))}
              </ul>
            </section>
          ))
        )}
      </div>
    </nav>
  )
}

function ConversationRow({ conversation }: { conversation: ConversationSummary }) {
  const pathname = usePathname()
  const router = useRouter()
  const href = `/chat/${conversation.id}`
  const isOpen = pathname === href
  const isAnswering = useStreamingAnswer(conversation.id)?.phase === "streaming"
  const [isRenaming, setIsRenaming] = useState(false)
  const [isConfirmOpen, setIsConfirmOpen] = useState(false)
  const updateConversation = useUpdateConversation(conversation.id)
  const deleteConversation = useDeleteConversation()

  function rename(title: string) {
    setIsRenaming(false)
    if (title.trim() && title.trim() !== conversation.title) {
      updateConversation.mutate({ title: title.trim() }, { onError: (error) => toast.error(error.message) })
    }
  }

  function confirmDelete() {
    deleteConversation.mutate(conversation.id, {
      onSuccess: () => {
        if (isOpen) {
          router.push("/chat")
        }
      },
      onError: (error) => toast.error(error.message),
    })
  }

  if (isRenaming) {
    return (
      <li>
        <Input
          defaultValue={conversation.title}
          aria-label="Chat name"
          maxLength={200}
          autoFocus
          onFocus={(event) => event.target.select()}
          onBlur={(event) => rename(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              rename(event.currentTarget.value)
            } else if (event.key === "Escape") {
              setIsRenaming(false)
            }
          }}
          className="h-8 rounded-xl"
        />
      </li>
    )
  }

  return (
    <li
      className={cn(
        "group/row relative flex items-center rounded-xl text-sm transition-colors hover:bg-muted",
        isOpen && "bg-primary/8 text-foreground hover:bg-primary/12"
      )}
    >
      {isOpen ? <span className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-primary" aria-hidden /> : null}
      <Link
        href={href}
        aria-current={isOpen ? "page" : undefined}
        className="min-w-0 flex-1 truncate rounded-xl py-1.5 pr-1 pl-3 outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
      >
        {conversation.title}
        {isAnswering ? <span className="sr-only"> (answering)</span> : null}
      </Link>
      {isAnswering ? (
        <span className="mr-2 size-1.5 shrink-0 animate-pulse rounded-full bg-primary" aria-hidden />
      ) : null}
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon-sm"
            className="mr-0.5 size-7 shrink-0 opacity-0 group-hover/row:opacity-100 focus-visible:opacity-100 data-[state=open]:opacity-100"
            aria-label={`More for ${conversation.title}`}
          >
            <MoreHorizontalIcon />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setIsRenaming(true)}>
            <PencilIcon /> Rename
          </DropdownMenuItem>
          <DropdownMenuItem variant="destructive" onSelect={() => setIsConfirmOpen(true)}>
            <Trash2Icon /> Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <ConfirmDialog
        open={isConfirmOpen}
        onOpenChange={setIsConfirmOpen}
        title={`Delete "${conversation.title}"?`}
        description="The chat and all its messages are deleted for good."
        confirmLabel="Delete chat"
        onConfirm={confirmDelete}
        isDestructive
      />
    </li>
  )
}
