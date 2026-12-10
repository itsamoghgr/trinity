"use client"

import { useEffect, useState } from "react"
import { QueryClientProvider } from "@tanstack/react-query"

import { ThemeProvider } from "@/components/theme-provider"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { SessionProvider } from "@/features/session/components/session-provider"
import { reportUncaughtErrors } from "@/lib/logger"
import { createQueryClient } from "@/lib/query-client"

/** Everything the whole app needs: theme, data loading, who is logged in, tooltips, pop-up messages,
 * and reporting errors nothing else caught. */
export function AppProviders({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(createQueryClient)

  useEffect(reportUncaughtErrors, [])

  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <SessionProvider>
          <TooltipProvider>
            {children}
            <Toaster position="bottom-right" richColors />
          </TooltipProvider>
        </SessionProvider>
      </QueryClientProvider>
    </ThemeProvider>
  )
}
