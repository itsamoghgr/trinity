import { QueryClient } from "@tanstack/react-query"

import { ApiError } from "@/lib/api-client"

const MAXIMUM_RETRIES = 2

/** Shared settings for loading data from the backend. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        // Retry only when the server or network failed, never when the answer was "not allowed" or "not found".
        retry: (failureCount, error) =>
          failureCount < MAXIMUM_RETRIES &&
          !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  })
}
