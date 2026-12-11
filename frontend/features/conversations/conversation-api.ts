import { callBackend, streamFromBackend } from "@/lib/api-client"

import type { Conversation, ConversationSummary, ConversationUpdateRequest } from "./conversation-types"

export function fetchMyConversations(): Promise<ConversationSummary[]> {
  return callBackend<ConversationSummary[]>("/api/conversations")
}

export function fetchConversation(conversationId: string): Promise<Conversation> {
  return callBackend<Conversation>(`/api/conversations/${conversationId}`)
}

export function createConversation(languageModelId: string): Promise<Conversation> {
  return callBackend<Conversation>("/api/conversations", {
    method: "POST",
    body: { language_model_id: languageModelId },
  })
}

export function updateConversation(
  conversationId: string,
  request: ConversationUpdateRequest
): Promise<ConversationSummary> {
  return callBackend<ConversationSummary>(`/api/conversations/${conversationId}`, { method: "PATCH", body: request })
}

export function deleteConversation(conversationId: string): Promise<void> {
  return callBackend<void>(`/api/conversations/${conversationId}`, { method: "DELETE" })
}

/** Sends a message; the answer comes back as OpenAI's server-sent events while the model writes it. */
export function sendMessage(conversationId: string, content: string, signal: AbortSignal) {
  return streamFromBackend(`/api/conversations/${conversationId}/messages`, { content }, signal)
}
