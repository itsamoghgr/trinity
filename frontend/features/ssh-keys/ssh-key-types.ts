/** Shapes from the backend's ssh_keys module (backend/app/modules/ssh_keys/schemas.py). */

export type SshKey = {
  id: string
  name: string
  public_key: string
  fingerprint: string
  key_type: string
  created_at: string
}

export type SshKeyCreateRequest = {
  name: string
  public_key: string
}
