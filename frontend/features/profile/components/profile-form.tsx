"use client"

import { useState } from "react"
import { toast } from "sonner"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"

import { useMyProfile, useUpdateMyFullName } from "../profile-hooks"

export function ProfileForm() {
  const { data: profile, isPending } = useMyProfile()

  if (isPending || !profile) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  // The key resets the form when the saved name changes.
  return <ProfileFormFields key={profile.full_name} fullName={profile.full_name} email={profile.email} roleName={profile.role_name} />
}

type ProfileFormFieldsProps = { fullName: string; email: string; roleName: string }

function ProfileFormFields({ fullName, email, roleName }: ProfileFormFieldsProps) {
  const [newFullName, setNewFullName] = useState(fullName)
  const updateMyFullName = useUpdateMyFullName()
  const hasChanges = newFullName.trim() !== fullName && newFullName.trim().length > 0

  function saveFullName(event: React.FormEvent) {
    event.preventDefault()
    updateMyFullName.mutate(newFullName.trim(), {
      onSuccess: () => toast.success("Your name was saved."),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <Card>
      <form onSubmit={saveFullName} className="flex flex-col gap-6">
        <CardHeader>
          <CardTitle>Profile</CardTitle>
          <CardDescription>How you appear to admins in Trinity.</CardDescription>
        </CardHeader>
        <CardContent className="flex max-w-xl flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label htmlFor="full-name">Full name</Label>
            <Input
              id="full-name"
              value={newFullName}
              onChange={(event) => setNewFullName(event.target.value)}
              maxLength={200}
              autoComplete="name"
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="email">Email</Label>
            <Input id="email" value={email} disabled />
            <p className="text-xs text-muted-foreground">Ask an admin if your email needs to change.</p>
          </div>
          <div className="flex flex-col gap-2">
            <Label>Role</Label>
            <div>
              <Badge variant="secondary">{roleName}</Badge>
            </div>
          </div>
        </CardContent>
        <CardFooter>
          <Button type="submit" disabled={!hasChanges || updateMyFullName.isPending}>
            {updateMyFullName.isPending ? "Saving…" : "Save"}
          </Button>
        </CardFooter>
      </form>
    </Card>
  )
}
