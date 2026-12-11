/** A model loaded by exo, as GET /api/inference/loads returns it. */
export type LanguageModelLoad = {
  id: string
  language_model_id: string
  hugging_face_repository: string
  /** loading: exo is reading it into memory; ready: it answers. */
  state: "loading" | "ready"
  /** "Pipeline" (layers per Mac) or "Tensor" (every layer across the Macs). */
  sharding: string
  /** "MlxRing" (over the network) or "MlxJaccl" (RDMA over Thunderbolt 5). */
  instance_kind: string
  layers_loaded: number | null
  total_layers: number | null
  /** The memory it holds on each of its Macs. */
  shares: { node_id: string; node_name: string; memory_in_gigabytes: number }[]
  loaded_by_full_name: string | null
  loaded_at: string
  last_used_at: string
}

export type UsageScope = "mine" | "everyone"

export type UsageTotals = { requests: number; prompt_tokens: number; completion_tokens: number }

/** Requests and tokens over the last days_covered days, as GET /api/inference/usage returns them. */
export type Usage = {
  scope: UsageScope
  days_covered: number
  totals: UsageTotals
  by_day: (UsageTotals & { day: string })[]
  by_model: (UsageTotals & { hugging_face_repository: string })[]
  /** Only for "everyone". full_name and email are null when the account was removed. */
  by_person: (UsageTotals & { user_id: string | null; full_name: string | null; email: string | null })[]
}

/** How one Mac's memory is split, in GB. */
export type MacMemory = {
  node_name: string
  is_online: boolean
  runs_language_models: boolean
  total_in_gigabytes: number
  kept_for_macos_in_gigabytes: number
  instances_in_gigabytes: number
  language_models_in_gigabytes: number
  free_in_gigabytes: number
}

/** How fast a model answered, over some requests. Speeds are null while there is nothing to measure. */
export type ModelSpeedTotals = {
  requests: number
  prompt_tokens: number
  completion_tokens: number
  /** Answer tokens per second, after the first token. */
  tokens_per_second: number | null
  /** The middle value, so one request that waited for the model to load does not skew it. */
  median_time_to_first_token_in_milliseconds: number | null
}

/** One model's speed over the last days_covered days (7), as GET /api/inference/speed lists them. */
export type ModelSpeedSummary = ModelSpeedTotals & { language_model_id: string; days_covered: number }

/** One model's speed and use per day over the last days_covered days (30), everyone's together. */
export type ModelSpeed = {
  language_model_id: string
  days_covered: number
  totals: ModelSpeedTotals
  by_day: (ModelSpeedTotals & { day: string })[]
}
