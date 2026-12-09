import type { NextConfig } from "next"

const isDevelopment = process.env.NODE_ENV === "development"

// In production Caddy sends /api to the backend and /auth/v1 to Supabase Auth before Next.js sees them.
// In development (npm run dev) Next.js does the same, so the browser always talks to one address.
const backendUrlForDevelopment = process.env.BACKEND_URL_FOR_DEVELOPMENT ?? "http://localhost:8000"
const supabaseAuthUrlForDevelopment =
  process.env.SUPABASE_AUTH_URL_FOR_DEVELOPMENT ?? "http://localhost:9999"

const nextConfig: NextConfig = {
  // Builds a small self-contained server for the Docker image (see Dockerfile).
  output: "standalone",
  async rewrites() {
    if (!isDevelopment) {
      return []
    }
    return [
      { source: "/api/:path*", destination: `${backendUrlForDevelopment}/api/:path*` },
      { source: "/auth/v1/:path*", destination: `${supabaseAuthUrlForDevelopment}/:path*` },
    ]
  },
}

export default nextConfig
