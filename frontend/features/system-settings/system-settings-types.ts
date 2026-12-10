/** Settings for all of Trinity, as GET /api/system-settings returns them. */
export type SystemSettings = {
  /** How long a model may go without requests before Trinity unloads it; null: never. */
  language_model_idle_unload_minutes: number | null
  /** Only whether there is one: the token itself is never shown again after it is saved. */
  has_hugging_face_token: boolean
  updated_at: string
}

/** Only the settings that are sent are changed. */
export type SystemSettingsUpdate = {
  language_model_idle_unload_minutes?: number | null
  /** null removes the token. */
  hugging_face_token?: string | null
}
