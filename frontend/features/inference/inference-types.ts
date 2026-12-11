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
