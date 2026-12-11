"use client"

import { useCallback, useSyncExternalStore } from "react"
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query"

import { useLanguageModelLoads } from "@/features/inference/inference-hooks"
import { useSession } from "@/features/session/session-hooks"

import {
  createConversation,
  deleteConversation,
  fetchConversation,
  fetchMyConversations,
  sendMessage,
  updateConversation,
} from "./conversation-api"
import type { ConversationUpdateRequest, StreamingAnswer } from "./conversation-types"

const conversationQueryKeys = {
  all: ["conversations"] as const,
  list: ["conversations", "mine"] as const,
  one: (conversationId: string) => ["conversations", "one", conversationId] as const,
}

export function useMyConversations() {
  const session = useSession()
  return useQuery({
    queryKey: conversationQueryKeys.list,
    queryFn: fetchMyConversations,
    enabled: session.status === "signed-in",
  })
}

export function useConversation(conversationId: string) {
  const session = useSession()
  return useQuery({
    queryKey: conversationQueryKeys.one(conversationId),
    queryFn: () => fetchConversation(conversationId),
    enabled: session.status === "signed-in",
  })
}

export function useCreateConversation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createConversation,
    onSuccess: (conversation) => {
      queryClient.setQueryData(conversationQueryKeys.one(conversation.id), conversation)
      return queryClient.invalidateQueries({ queryKey: conversationQueryKeys.list })
    },
  })
}

export function useUpdateConversation(conversationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: ConversationUpdateRequest) => updateConversation(conversationId, request),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: conversationQueryKeys.all }),
  })
}

export function useDeleteConversation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: deleteConversation,
    onSuccess: (_, conversationId) => {
      queryClient.removeQueries({ queryKey: conversationQueryKeys.one(conversationId) })
      return queryClient.invalidateQueries({ queryKey: conversationQueryKeys.list })
    },
  })
}

/** Whether the model answers at once (loaded), or has to load first. */
export function useIsModelLoaded(languageModelId: string | null): boolean {
  const { data: loads } = useLanguageModelLoads()
  return Boolean(loads?.some((load) => load.language_model_id === languageModelId && load.state === "ready"))
}

// ── Answers while they stream in ───────────────────────────────────────────
// Kept outside React, per conversation, so an answer carries on when the person opens another chat and
// comes back. One answer at a time per conversation.

const streamingAnswers = new Map<string, StreamingAnswer>()
const stopControllers = new Map<string, AbortController>()
const listeners = new Set<() => void>()

function setStreamingAnswer(conversationId: string, answer: StreamingAnswer | null) {
  if (answer === null) {
    streamingAnswers.delete(conversationId)
  } else {
    streamingAnswers.set(conversationId, answer)
  }
  listeners.forEach((listener) => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** The answer streaming into this conversation now, or null. */
export function useStreamingAnswer(conversationId: string | null): StreamingAnswer | null {
  return useSyncExternalStore(
    subscribe,
    () => (conversationId ? (streamingAnswers.get(conversationId) ?? null) : null),
    () => null
  )
}

/** Sends a message and streams the answer in; returns send and stop for one conversation. */
export function useSendMessage() {
  const queryClient = useQueryClient()
  const send = useCallback(
    (conversationId: string, content: string) => startAnswer(queryClient, conversationId, content),
    [queryClient]
  )
  const stop = useCallback((conversationId: string) => stopControllers.get(conversationId)?.abort(), [])
  return { send, stop }
}

async function startAnswer(queryClient: QueryClient, conversationId: string, question: string) {
  const current = streamingAnswers.get(conversationId)
  if (current && current.phase !== "failed") {
    return
  }
  const controller = new AbortController()
  stopControllers.set(conversationId, controller)
  let answer: StreamingAnswer = { conversationId, question, text: "", phase: "waiting", error: null }
  setStreamingAnswer(conversationId, answer)

  try {
    const body = await sendMessage(conversationId, question, controller.signal)
    // The title comes from the first message: the list shows it while the answer streams.
    void queryClient.invalidateQueries({ queryKey: conversationQueryKeys.list })
    for await (const piece of readAnswerPieces(body)) {
      answer = { ...answer, text: answer.text + piece, phase: "streaming" }
      setStreamingAnswer(conversationId, answer)
    }
  } catch (error) {
    if (!controller.signal.aborted) {
      answer = {
        ...answer,
        phase: "failed",
        error: error instanceof Error ? error.message : "The answer broke off.",
      }
    }
  } finally {
    stopControllers.delete(conversationId)
    // The saved conversation replaces the streamed text; a failure stays shown until the next message.
    await queryClient.invalidateQueries({ queryKey: conversationQueryKeys.all })
    setStreamingAnswer(conversationId, answer.phase === "failed" ? answer : null)
  }
}

/** The pieces of text in OpenAI's server-sent events ("data: {...}" lines, each with choices[0].delta.content). */
async function* readAnswerPieces(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) {
        return
      }
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split("\n")
      buffer = lines.pop() ?? ""
      for (const line of lines) {
        const piece = readPiece(line.trim())
        if (piece) {
          yield piece
        }
      }
    }
  } finally {
    reader.releaseLock()
  }
}

function readPiece(line: string): string | null {
  if (!line.startsWith("data:")) {
    return null
  }
  const data = line.slice("data:".length).trim()
  if (data === "[DONE]") {
    return null
  }
  try {
    const event = JSON.parse(data) as {
      choices?: { delta?: { content?: unknown } }[]
      error?: { message?: string }
    }
    if (event.error?.message) {
      throw new Error(event.error.message)
    }
    const content = event.choices?.[0]?.delta?.content
    return typeof content === "string" ? content : null
  } catch (error) {
    if (error instanceof SyntaxError) {
      return null
    }
    throw error
  }
}
