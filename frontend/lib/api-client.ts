import { getSupabaseClient } from "@/lib/supabase-client"

const REQUEST_ID_HEADER = "X-Request-ID"

/** An error answer from the backend, with a message that can be shown to the person. */
export class ApiError extends Error {
  readonly status: number
  /** The backend's id for this request (X-Request-ID): the same id is on its log lines. */
  readonly requestId: string | null

  constructor(message: string, status: number, requestId: string | null = null) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.requestId = requestId
  }
}

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"
  body?: unknown
}

/**
 * The one function that calls the Trinity backend. Every feature's *-api.ts file uses it.
 * It adds the login token and turns error answers into an ApiError with a readable message.
 */
export async function callBackend<ResponseBody>(
  path: string,
  options: RequestOptions = {}
): Promise<ResponseBody> {
  const { data } = await getSupabaseClient().auth.getSession()
  const accessToken = data.session?.access_token

  const headers: Record<string, string> = {}
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`
  }
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json"
  }

  let response: Response
  try {
    response = await fetch(path, {
      method: options.method ?? "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    })
  } catch {
    throw new ApiError("Cannot reach Trinity. Check your connection and try again.", 0)
  }

  if (response.status === 204) {
    return undefined as ResponseBody
  }
  const responseBody: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const requestId = response.headers.get(REQUEST_ID_HEADER)
    let message = readErrorMessage(responseBody, response.status)
    // A server fault: the reference lets an admin find exactly this request in the backend's logs.
    if (response.status >= 500 && requestId) {
      message = `${message} (reference: ${requestId})`
    }
    throw new ApiError(message, response.status, requestId)
  }
  return responseBody as ResponseBody
}

/**
 * Posts to the backend and hands back the answer's body as it streams in, for answers that arrive bit by bit
 * (server-sent events). Errors before the stream starts become an ApiError, as with callBackend.
 * signal: aborting it stops the request.
 */
export async function streamFromBackend(
  path: string,
  body: unknown,
  signal: AbortSignal
): Promise<ReadableStream<Uint8Array>> {
  const { data } = await getSupabaseClient().auth.getSession()
  const accessToken = data.session?.access_token
  const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "text/event-stream" }
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`
  }

  let response: Response
  try {
    response = await fetch(path, { method: "POST", headers, body: JSON.stringify(body), signal })
  } catch (error) {
    if (signal.aborted) {
      throw error
    }
    throw new ApiError("Cannot reach Trinity. Check your connection and try again.", 0)
  }
  if (!response.ok || !response.body) {
    const responseBody: unknown = await response.json().catch(() => null)
    const requestId = response.headers.get(REQUEST_ID_HEADER)
    let message = readErrorMessage(responseBody, response.status)
    if (response.status >= 500 && response.status !== 503 && requestId) {
      message = `${message} (reference: ${requestId})`
    }
    throw new ApiError(message, response.status, requestId)
  }
  return response.body
}

/** The backend answers { detail: "message" }, or a list of problems when a form field is invalid.
 * Answers passed on from the language models have OpenAI's shape: { error: { message } }. */
function readErrorMessage(responseBody: unknown, status: number): string {
  if (responseBody && typeof responseBody === "object" && "error" in responseBody) {
    const error = (responseBody as { error: unknown }).error
    if (error && typeof error === "object" && typeof (error as { message?: unknown }).message === "string") {
      return (error as { message: string }).message
    }
  }
  if (responseBody && typeof responseBody === "object" && "detail" in responseBody) {
    const detail = (responseBody as { detail: unknown }).detail
    if (typeof detail === "string") {
      return detail
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const firstProblem = detail[0] as { loc?: unknown[]; msg?: string }
      const fieldName = firstProblem.loc?.at(-1)
      const readableFieldName =
        typeof fieldName === "string" ? fieldName.replaceAll("_", " ") : "value"
      return `${readableFieldName}: ${firstProblem.msg ?? "is not valid"}`
    }
  }
  if (status >= 500) {
    return "Something went wrong on the Trinity server. Try again in a moment."
  }
  return "The request could not be completed."
}
