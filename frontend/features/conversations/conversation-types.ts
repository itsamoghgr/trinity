/** One of my chats, as GET /api/conversations lists it. */
export type ConversationSummary = {
  id: string
  title: string
  /** null when the model has left the library: the chat can be read, and carried on with another model. */
  language_model_id: string | null
  hugging_face_repository: string
  created_at: string
  updated_at: string
}

export type ConversationMessage = {
  id: string
  role: "user" | "assistant"
  content: string
  /** false: the answer was stopped or broke off, and is saved as far as it got. */
  is_complete: boolean
  created_at: string
}

export type Conversation = ConversationSummary & { messages: ConversationMessage[] }

export type ConversationUpdateRequest = { title?: string; language_model_id?: string }

/** An answer while it streams in. */
export type StreamingAnswer = {
  conversationId: string
  /** The message being answered, shown until the saved conversation comes back. */
  question: string
  text: string
  /** waiting: nothing has come back yet (the model may be loading); streaming: text is coming in. */
  phase: "waiting" | "streaming" | "failed"
  error: string | null
}
