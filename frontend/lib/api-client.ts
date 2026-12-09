import { getSupabaseClient } from "@/lib/supabase-client"

/** An error answer from the backend, with a message that can be shown to the person. */
export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = "ApiError"
    this.status = status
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
    throw new ApiError(readErrorMessage(responseBody, response.status), response.status)
  }
  return responseBody as ResponseBody
}

/** The backend answers { detail: "message" }, or a list of problems when a form field is invalid. */
function readErrorMessage(responseBody: unknown, status: number): string {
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
