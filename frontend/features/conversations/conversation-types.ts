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
  /** Answers only: what the model thought before answering, and for how long (null when it did not think). */
  reasoning: string | null
  thinking_duration_in_milliseconds: number | null
  /** Answers only, as far as known (null for my messages, and answers saved before they were measured).
   * completion_tokens include the thinking. */
  prompt_tokens: number | null
  completion_tokens: number | null
  /** From sending the message to the first piece of the answer, waiting for the model to load included. */
  time_to_first_token_in_milliseconds: number | null
  duration_in_milliseconds: number | null
  /** Answer tokens per second, after the first one. */
  tokens_per_second: number | null
}

export type Conversation = ConversationSummary & { messages: ConversationMessage[] }

export type ConversationUpdateRequest = { title?: string; language_model_id?: string }

/** An answer while it streams in. */
export type StreamingAnswer = {
  conversationId: string
  /** The message being answered, shown until the saved conversation comes back. */
  question: string
  /** What the model thinks before answering (models such as Qwen3), streamed in before the answer. */
  reasoning: string
  text: string
  /** waiting: nothing has come back yet (the model may be loading); streaming: text is coming in. */
  phase: "waiting" | "streaming" | "failed"
  error: string | null
  /** When the message was sent, when the first piece of any kind came (thinking or answer), and when the
   * answer's own text began (performance.now()), for the live figures. */
  sentAt: number
  firstPieceAt: number | null
  firstAnswerPieceAt: number | null
  /** Pieces so far, thinking included: exo sends about one token per piece. */
  pieceCount: number
}
