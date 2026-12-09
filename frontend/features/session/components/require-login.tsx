"use client"

import { useEffect } from "react"
import { usePathname, useRouter } from "next/navigation"
import { LockIcon } from "lucide-react"

import { LoadingSpinner } from "@/components/shared/loading-spinner"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { useMyProfile } from "@/features/profile/profile-hooks"
import { ApiError } from "@/lib/api-client"

import { useNeedsSecondFactor, useSession, useSignOut } from "../session-hooks"

/** Shows the portal only to people who are logged in and have an enabled Trinity account. */
export function RequireLogin({ children }: { children: React.ReactNode }) {
  const router = useRouter()
  const pathname = usePathname()
  const session = useSession()
  const profile = useMyProfile()
  const signOut = useSignOut()
  const { mutate: checkIfSecondFactorIsNeeded } = useNeedsSecondFactor()

  useEffect(() => {
    const loginPage = `/login?next=${encodeURIComponent(pathname)}`
    if (session.status === "signed-out") {
      router.replace(loginPage)
    }
    if (session.status === "signed-in") {
      checkIfSecondFactorIsNeeded(undefined, {
        onSuccess: (isNeeded) => {
          if (isNeeded) {
            router.replace(loginPage)
          }
        },
      })
    }
  }, [session.status, pathname, router, checkIfSecondFactorIsNeeded])

  // The backend refuses accounts that were disabled or never approved.
  if (profile.error instanceof ApiError && profile.error.status === 403) {
    return (
      <div className="flex min-h-svh items-center justify-center p-6">
        <Card className="w-full max-w-sm text-center">
          <CardHeader>
            <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-muted">
              <LockIcon className="size-6 text-muted-foreground" />
            </div>
            <CardTitle className="text-xl">No access</CardTitle>
            <CardDescription>{profile.error.message}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button variant="outline" onClick={() => signOut.mutate()}>
              Log out
            </Button>
          </CardContent>
        </Card>
      </div>
    )
  }

  if (session.status !== "signed-in" || !profile.data) {
    return (
      <div className="flex min-h-svh items-center justify-center" aria-live="polite">
        <LoadingSpinner size="large" label="Loading" />
      </div>
    )
  }

  return children
}
