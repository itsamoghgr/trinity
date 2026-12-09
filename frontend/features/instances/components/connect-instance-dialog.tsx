"use client"

import { TerminalIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"

import type { Instance } from "../instance-types"
import { describeHowInstanceIsReached, InstanceConnectionDetails } from "./instance-connection-details"

type ConnectInstanceDialogProps = {
  instance: Instance
}

/** A Connect button that opens how to reach a running instance. Shows nothing unless it is running. */
export function ConnectInstanceDialog({ instance }: ConnectInstanceDialogProps) {
  if (!instance.ssh_command || !instance.ip_address) {
    return null
  }

  return (
    <Dialog>
      <DialogTrigger asChild>
        {/* On phones only the icon shows, so the row keeps its room for the name and status. */}
        <Button variant="outline" size="sm" aria-label={`Connect to ${instance.name}`}>
          <TerminalIcon />
          <span className="hidden sm:inline">Connect</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Connect to {instance.name}</DialogTitle>
          <DialogDescription>{describeHowInstanceIsReached(instance)}</DialogDescription>
        </DialogHeader>
        <InstanceConnectionDetails instance={instance} />
      </DialogContent>
    </Dialog>
  )
}
