"use client"

import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { useRouter } from "next/navigation"
import { LockIcon, RotateCcwIcon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useLanguageModels } from "@/features/language-models/language-model-hooks"
import { useLanguageModelLoads } from "@/features/inference/inference-hooks"

import {
  useConversation,
  useCreateConversation,
  useIsModelLoaded,
  useSendMessage,
  useStreamingAnswer,
  useUpdateConversation,
} from "../conversation-hooks"
import type { Conversation, StreamingAnswer } from "../conversation-types"
import { ChatComposer } from "./chat-composer"
import { ChatMessage } from "./chat-message"
import { SavedAnswerStatistics, StreamingAnswerStatistics } from "./chat-message-statistics"
import { ModelPicker } from "./model-picker"

/** How close to the bottom (in pixels) counts as following the answer: it then scrolls along as it grows. */
const FOLLOWING_DISTANCE = 120

/** One chat, or a new one when conversationId is null: its messages, the answer streaming in, and the box to
 * write in. */
export function ChatView({ conversationId }: { conversationId: string | null }) {
  return conversationId ? <OpenChat conversationId={conversationId} /> : <NewChat />
}

function NewChat() {
  const router = useRouter()
  const { data: languageModels } = useLanguageModels()
  const { data: loads } = useLanguageModelLoads()
  const [chosenModelId, setChosenModelId] = useState<string | null>(null)
  const createConversation = useCreateConversation()
  const { send } = useSendMessage()

  // Until one is chosen: a model that is loaded now (it answers at once), else the first in the library.
  const loadedModelId = loads?.find((load) => load.state === "ready")?.language_model_id
  const modelId = chosenModelId ?? loadedModelId ?? languageModels?.[0]?.id ?? null

  function start(content: string) {
    if (!modelId) {
      return
    }
    createConversation.mutate(modelId, {
      onSuccess: (conversation) => {
        void send(conversation.id, content)
        router.push(`/chat/${conversation.id}`)
      },
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <ChatFrame
      composer={
        <ChatComposer
          onSend={start}
          isAnswering={createConversation.isPending}
          onStop={() => undefined}
          blockedReason={
            languageModels?.length === 0 ? "There are no models in the library yet. Ask an admin to add one." : null
          }
        >
          <ModelPicker value={modelId} onChange={setChosenModelId} />
        </ChatComposer>
      }
    >
      <div className="m-auto flex max-w-md flex-col items-center gap-2 py-16 text-center">
        <h1 className="text-2xl font-semibold tracking-tight text-balance">New chat</h1>
        <p className="text-sm text-balance text-muted-foreground">
          The models run on Trinity&rsquo;s own Macs: nothing you write leaves the office.
        </p>
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <LockIcon className="size-3" aria-hidden /> Only you can read your chats, admins included.
        </p>
      </div>
    </ChatFrame>
  )
}

function OpenChat({ conversationId }: { conversationId: string }) {
  const { data: conversation, error } = useConversation(conversationId)
  const streamingAnswer = useStreamingAnswer(conversationId)
  const { send, stop } = useSendMessage()
  const updateConversation = useUpdateConversation(conversationId)
  const isAnswering = streamingAnswer !== null && streamingAnswer.phase !== "failed"

  if (error) {
    return (
      <ChatFrame>
        <p className="m-auto text-sm text-destructive">{error.message}</p>
      </ChatFrame>
    )
  }
  if (!conversation) {
    return (
      <ChatFrame>
        <div className="flex flex-col gap-6 py-8">
          <Skeleton className="ml-auto h-10 w-1/2 rounded-3xl" />
          <Skeleton className="h-24 w-full" />
        </div>
      </ChatFrame>
    )
  }

  function changeModel(languageModelId: string) {
    updateConversation.mutate(
      { language_model_id: languageModelId },
      { onError: (updateError) => toast.error(updateError.message) }
    )
  }

  return (
    <ChatFrame
      followKey={`${conversation.messages.length}:${streamingAnswer?.text.length ?? 0}:${streamingAnswer?.phase}`}
      composer={
        <ChatComposer
          onSend={(content) => void send(conversationId, content)}
          isAnswering={isAnswering}
          onStop={() => stop(conversationId)}
          blockedReason={
            conversation.language_model_id === null
              ? `${conversation.hugging_face_repository} has left the library. Choose another model to carry on.`
              : null
          }
        >
          <ModelPicker
            value={conversation.language_model_id}
            onChange={changeModel}
            disabled={isAnswering || updateConversation.isPending}
          />
        </ChatComposer>
      }
    >
      <Messages conversation={conversation} streamingAnswer={streamingAnswer} onRetry={send} />
    </ChatFrame>
  )
}

function Messages({
  conversation,
  streamingAnswer,
  onRetry,
}: {
  conversation: Conversation
  streamingAnswer: StreamingAnswer | null
  onRetry: (conversationId: string, content: string) => void
}) {
  const isModelLoaded = useIsModelLoaded(conversation.language_model_id)
  const { data: languageModels } = useLanguageModels()
  const contextLength =
    languageModels?.find((languageModel) => languageModel.id === conversation.language_model_id)?.context_length ??
    null
  const lastMessage = conversation.messages.at(-1)
  // The question is saved before the answer starts; until the saved chat comes back it is shown from here.
  const showsQuestion =
    streamingAnswer !== null && !(lastMessage?.role === "user" && lastMessage.content === streamingAnswer.question)

  if (conversation.messages.length === 0 && streamingAnswer === null) {
    return <p className="m-auto text-sm text-muted-foreground">Write the first message below.</p>
  }

  return (
    <div className="flex flex-col gap-6 py-6">
      {conversation.messages.map((message) => (
        <ChatMessage
          key={message.id}
          role={message.role}
          content={message.content}
          isIncomplete={!message.is_complete}
          reasoning={message.reasoning}
          thinkingDurationInMilliseconds={message.thinking_duration_in_milliseconds}
          statistics={
            message.role === "assistant" ? (
              <SavedAnswerStatistics message={message} contextLength={contextLength} />
            ) : undefined
          }
        />
      ))}
      {streamingAnswer ? (
        <>
          {showsQuestion ? <ChatMessage role="user" content={streamingAnswer.question} /> : null}
          {streamingAnswer.phase === "waiting" ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
              <span className="size-2 animate-pulse rounded-full bg-primary" aria-hidden />
              {isModelLoaded
                ? "Waiting for the model…"
                : "Loading the model on the Macs. The first answer can take a minute or two."}
            </p>
          ) : streamingAnswer.text || streamingAnswer.reasoning ? (
            <ChatMessage
              role="assistant"
              content={streamingAnswer.text}
              isStreaming={streamingAnswer.phase === "streaming"}
              reasoning={streamingAnswer.reasoning}
              isThinking={streamingAnswer.phase === "streaming" && streamingAnswer.firstAnswerPieceAt === null}
              thinkingDurationInMilliseconds={
                streamingAnswer.firstPieceAt !== null && streamingAnswer.firstAnswerPieceAt !== null
                  ? streamingAnswer.firstAnswerPieceAt - streamingAnswer.firstPieceAt
                  : null
              }
              statistics={<StreamingAnswerStatistics answer={streamingAnswer} />}
            />
          ) : null}
          {streamingAnswer.phase === "failed" ? (
            <div
              role="alert"
              className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm"
            >
              <span className="min-w-0 flex-1">{streamingAnswer.error}</span>
              <Button size="sm" variant="outline" onClick={() => onRetry(conversation.id, streamingAnswer.question)}>
                <RotateCcwIcon /> Try again
              </Button>
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  )
}

/** The chat's frame: messages scroll above, the composer stays at the bottom. followKey changes as messages
 * come in; the view then scrolls down, unless the person has scrolled up to read. */
function ChatFrame({
  children,
  composer,
  followKey,
}: {
  children: React.ReactNode
  composer?: React.ReactNode
  followKey?: string
}) {
  const scroller = useRef<HTMLDivElement>(null)
  const isFollowing = useRef(true)

  useLayoutEffect(() => {
    const element = scroller.current
    if (element && isFollowing.current) {
      element.scrollTop = element.scrollHeight
    }
  }, [followKey])

  useEffect(() => {
    const element = scroller.current
    if (!element) {
      return
    }
    const follow = () => {
      isFollowing.current = element.scrollHeight - element.scrollTop - element.clientHeight < FOLLOWING_DISTANCE
    }
    element.addEventListener("scroll", follow, { passive: true })
    return () => element.removeEventListener("scroll", follow)
  }, [])

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div ref={scroller} className="flex min-h-0 flex-1 flex-col overflow-y-auto px-1">
        <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col">{children}</div>
      </div>
      {composer ? <div className="mx-auto w-full max-w-3xl pt-2">{composer}</div> : null}
    </section>
  )
}
