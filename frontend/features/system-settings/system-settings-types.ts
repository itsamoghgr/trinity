/** Settings for all of Trinity, as GET /api/system-settings returns them. */
export type SystemSettings = {
  /** How long a model may go without requests before Trinity unloads it; null: never. */
  language_model_idle_unload_minutes: number | null
  updated_at: string
}

/** Only the settings that are sent are changed. */
export type SystemSettingsUpdate = {
  language_model_idle_unload_minutes?: number | null
}
