/** A key to the language model gateway (/v1), as GET /api/api-keys returns it. The key itself is never sent
 * again after it was made. */
export type ApiKey = {
  id: string
  name: string
  /** The start of the key, for example "trinity_Ab3x", to tell keys apart. */
  visible_prefix: string
  /** null: never expires. */
  expires_at: string | null
  last_used_at: string | null
  created_at: string
  owner_user_id: string
  owner_full_name: string | null
}

/** Only in the answer to making a key: the key itself, shown once. */
export type CreatedApiKey = ApiKey & { key: string }

/** null: never expires. */
export type ApiKeyLifetime = 30 | 90 | 365 | null

export type ApiKeyCreateRequest = { name: string; expires_in_days: ApiKeyLifetime }
