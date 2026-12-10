import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query"

import { ApiError } from "@/lib/api-client"
import { describeError, logger } from "@/lib/logger"

const MAXIMUM_RETRIES = 2

/**
 * A failure that is not an answer from the backend is a bug in the portal (for example reading a field that
 * is not there): report it. Backend answers (ApiError) are already in the backend's own logs.
 */
function reportUnexpectedError(error: unknown): void {
  if (!(error instanceof ApiError)) {
    logger.error(`Loading or saving data failed: ${describeError(error)}`, { error })
  }
}

/** Shared settings for loading data from the backend. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({ onError: reportUnexpectedError }),
    mutationCache: new MutationCache({ onError: reportUnexpectedError }),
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
