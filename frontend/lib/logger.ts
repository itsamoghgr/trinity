import { getSupabaseClient } from "@/lib/supabase-client"

/**
 * Logging for the portal in the browser.
 *
 *   logger.error("Could not read the instance list", { error })
 *   logger.warning("...")   logger.info("...")   logger.debug("...")
 *
 * Every line goes to the browser console. Errors and warnings are also reported to the backend
 * (POST /api/client-logs), which writes them next to its own log lines with the person's user id,
 * so problems people meet in their browser can be found in the server logs.
 *
 * What is sent is kept small and safe: only the page path (never the ?query or #part, where login tokens and
 * codes travel), the message and the stack. Nothing is sent without a login, and at most a few reports a minute.
 * Errors from backend answers are not reported: the backend has already logged those itself.
 */

type LogLevel = "debug" | "info" | "warning" | "error"
type ReportedLevel = Extract<LogLevel, "warning" | "error">

type LogDetails = {
  /** The thrown value, when there is one. Its name and stack are reported. */
  error?: unknown
  /** The X-Request-ID of a backend answer this is about, to find the backend's lines for it. */
  failedRequestId?: string
}

const CLIENT_LOGS_PATH = "/api/client-logs"
// The backend allows 30 a minute per person; the browser stays well below that.
const MAXIMUM_REPORTS_PER_MINUTE = 10
// The same message again within this time is not sent again, for errors that repeat on every render.
const SAME_REPORT_QUIET_TIME_IN_MILLISECONDS = 60_000
// The limits the backend accepts.
const MAXIMUM_MESSAGE_LENGTH = 2_000
const MAXIMUM_STACK_LENGTH = 8_000

const recentReportTimes: number[] = []
const lastReportTimeByMessage = new Map<string, number>()

function writeToConsole(
  level: LogLevel,
  message: string,
  details?: LogDetails
): void {
  const consoleMethod = level === "warning" ? "warn" : level
  const extras = details ? [details] : []
  console[consoleMethod](`[trinity] ${message}`, ...extras)
}

function mayReportNow(message: string): boolean {
  const now = Date.now()
  while (recentReportTimes.length > 0 && recentReportTimes[0] < now - 60_000) {
    recentReportTimes.shift()
  }
  const lastReportTime = lastReportTimeByMessage.get(message)
  if (
    lastReportTime !== undefined &&
    now - lastReportTime < SAME_REPORT_QUIET_TIME_IN_MILLISECONDS
  ) {
    return false
  }
  if (recentReportTimes.length >= MAXIMUM_REPORTS_PER_MINUTE) {
    return false
  }
  recentReportTimes.push(now)
  lastReportTimeByMessage.set(message, now)
  return true
}

async function reportToBackend(
  level: ReportedLevel,
  message: string,
  details?: LogDetails
): Promise<void> {
  if (typeof window === "undefined" || !mayReportNow(message)) {
    return
  }
  const { data } = await getSupabaseClient().auth.getSession()
  const accessToken = data.session?.access_token
  if (!accessToken) {
    return // the backend only takes reports from logged-in people
  }

  const error = details?.error
  const report = {
    level,
    message: message.slice(0, MAXIMUM_MESSAGE_LENGTH),
    page_path: window.location.pathname,
    error_name: error instanceof Error ? error.name.slice(0, 200) : null,
    stack:
      error instanceof Error && error.stack
        ? error.stack.slice(0, MAXIMUM_STACK_LENGTH)
        : null,
    failed_request_id: details?.failedRequestId ?? null,
  }
  await fetch(CLIENT_LOGS_PATH, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(report),
    // Still sent when the page is closing.
    keepalive: true,
  })
}

function log(level: LogLevel, message: string, details?: LogDetails): void {
  writeToConsole(level, message, details)
  if (level === "error" || level === "warning") {
    // A report that cannot be sent is only lost: reporting must never cause another error.
    reportToBackend(level, message, details).catch(() => undefined)
  }
}

export const logger = {
  debug: (message: string, details?: LogDetails) => {
    if (process.env.NODE_ENV !== "production") {
      log("debug", message, details)
    }
  },
  info: (message: string, details?: LogDetails) =>
    log("info", message, details),
  warning: (message: string, details?: LogDetails) =>
    log("warning", message, details),
  error: (message: string, details?: LogDetails) =>
    log("error", message, details),
}

/** A readable one-line description of any thrown value. */
export function describeError(error: unknown): string {
  if (error instanceof Error) {
    return `${error.name}: ${error.message}`
  }
  return typeof error === "string" ? error : "An unknown error was thrown."
}

/**
 * Reports errors nothing else caught: a crash in an event handler, or a promise nobody waited for.
 * Called once, when the app starts; returns a function that stops listening.
 */
export function reportUncaughtErrors(): () => void {
  function handleError(event: ErrorEvent) {
    logger.error(
      `Uncaught error: ${describeError(event.error ?? event.message)}`,
      { error: event.error }
    )
  }
  function handleUnhandledRejection(event: PromiseRejectionEvent) {
    logger.error(
      `Unhandled promise rejection: ${describeError(event.reason)}`,
      { error: event.reason }
    )
  }
  window.addEventListener("error", handleError)
  window.addEventListener("unhandledrejection", handleUnhandledRejection)
  return () => {
    window.removeEventListener("error", handleError)
    window.removeEventListener("unhandledrejection", handleUnhandledRejection)
  }
}
