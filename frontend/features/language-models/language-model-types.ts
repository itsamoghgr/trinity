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
  /** Whether its chat template takes tools (function calling); null until read from Hugging Face. */
  supports_tools: boolean | null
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
/** Whether a model fits in the memory the Macs have for instances and models. unknown: its size could not
 * be read, or no Mac is registered yet. */
export type MacFit = "one_mac" | "several_macs" | "too_big" | "unknown"

/** One MLX text model Hugging Face found, as GET /api/language-models/search lists it: those that fit first.
 * Not checked in full yet. */
export type HuggingFaceSearchResult = {
  hugging_face_repository: string
  downloads: number
  likes: number
  last_modified: string | null
  /** 4 for a model tagged "4-bit"; null when Hugging Face does not say. */
  quantization_bits: number | null
  is_gated: boolean
  is_in_library: boolean
  /** The .safetensors files together, and the memory estimated from them as the check does; null when unknown. */
  weights_size_in_bytes: number | null
  estimated_memory_in_gigabytes: number | null
  fit: MacFit
  /** The fewest Macs it fits across; null when it does not fit or its size is unknown. */
  macs_needed: number | null
}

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
  /** Whether its chat template takes tools (function calling); null when it could not be read. */
  supports_tools: boolean | null
  /** null while no Mac is registered. */
  fits_on_one_mac: boolean | null
}
