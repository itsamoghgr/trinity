import { createClient, type SupabaseClient } from "@supabase/supabase-js"

let supabaseClient: SupabaseClient | null = null

/**
 * The connection to Supabase Auth (log in, passwords, 2FA). Only used in the browser.
 *
 * Supabase Auth is served from the same address as the portal, at /auth/v1
 * (Caddy in production, next.config.ts rewrites in development).
 */
export function getSupabaseClient(): SupabaseClient {
  if (typeof window === "undefined") {
    throw new Error("Supabase Auth can only be used in the browser.")
  }
  if (supabaseClient === null) {
    supabaseClient = createClient(
      window.location.origin,
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "",
      {
        auth: {
          persistSession: true,
          autoRefreshToken: true,
          // Invite and password reset links arrive with the login in the address; read it from there.
          detectSessionInUrl: true,
          flowType: "implicit",
        },
      }
    )
  }
  return supabaseClient
}
