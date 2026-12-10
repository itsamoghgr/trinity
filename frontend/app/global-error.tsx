"use client"

import { useEffect } from "react"

import "./globals.css"
import { Button } from "@/components/ui/button"
import { describeError, logger } from "@/lib/logger"

/**
 * Shown when a page crashes while drawing and nothing closer caught it. It replaces the whole app,
 * so it brings its own <html> and <body>. The crash is reported to the backend's logs.
 */
export default function GlobalError({
  error,
  retry,
}: {
  error: unknown
  retry: () => void
}) {
  useEffect(() => {
    logger.error(`The portal crashed: ${describeError(error)}`, { error })
  }, [error])

  return (
    <html lang="en">
      <body className="flex min-h-svh items-center justify-center p-6 font-sans antialiased">
        <main className="flex max-w-md flex-col items-center gap-4 rounded-3xl bg-card glass-surface p-8 text-center">
          <h1 className="text-xl font-semibold">Something went wrong</h1>
          <p className="text-sm text-muted-foreground">
            This page stopped working. The problem was reported. Try again, or
            reload the page.
          </p>
          <Button onClick={() => retry()}>Try again</Button>
        </main>
      </body>
    </html>
  )
}
