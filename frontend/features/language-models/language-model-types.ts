/** A model in the library, as GET /api/language-models returns it. */
export type LanguageModel = {
  id: string
  /** For example "mlx-community/Qwen3-4B-4bit". */
  hugging_face_repository: string
  /** The commit it was checked at; every Mac downloads exactly this one. */
  revision: string
  weights_size_in_bytes: number
  estimated_memory_in_gigabytes: number
  architecture: string
  /** 4 for a 4-bit model; null when not quantized. */
  quantization_bits: number | null
  /** The longest conversation it takes, in tokens. */
  context_length: number | null
  license: string | null
  is_gated: boolean
  added_by_user_id: string | null
  added_by_full_name: string | null
  can_be_removed_by_me: boolean
  created_at: string
  /** On each Mac with language models switched on. */
  copies: LanguageModelCopy[]
}

/** A model on one Mac's disk, or on its way there. */
export type LanguageModelCopy = {
  node_id: string
  node_name: string
  /** waiting: for another Mac to finish downloading it, to copy it from that one. */
  state: "waiting" | "downloading" | "copying" | "ready" | "failed"
  /** hugging_face, or mac: copied from another Mac over Thunderbolt. */
  source: "hugging_face" | "mac" | null
  source_node_name: string | null
  bytes_done: number
  bytes_total: number | null
  problem: string | null
  updated_at: string
}

/** What Trinity found out about a Hugging Face model before adding it. */
export type LanguageModelCheck = {
  hugging_face_repository: string
  can_be_added: boolean
  /** Why it cannot be added, in plain words; empty when it can. */
  problems: string[]
  revision: string | null
  weights_size_in_bytes: number | null
  estimated_memory_in_gigabytes: number | null
  architecture: string | null
  quantization_bits: number | null
  context_length: number | null
  license: string | null
  is_gated: boolean | null
  /** null while no Mac is registered. */
  fits_on_one_mac: boolean | null
}
