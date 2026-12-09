"use client"

import { useEffect, useState } from "react"

import { listenToSessionChanges, readCurrentSession } from "../session-api"
import { SessionContext } from "../session-hooks"
import type { SessionState } from "../session-types"

/** Keeps track of who is logged in, for the whole portal. */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<SessionState>({ status: "loading", email: null })

  useEffect(() => {
    let isMounted = true
    readCurrentSession().then((currentSession) => {
      if (isMounted) {
        setSession(currentSession)
      }
    })
    const stopListening = listenToSessionChanges(setSession)
    return () => {
      isMounted = false
      stopListening()
    }
  }, [])

  return <SessionContext value={session}>{children}</SessionContext>
}
