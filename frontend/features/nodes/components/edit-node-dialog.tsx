"use client"

import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"

import { useUpdateNode } from "../node-hooks"
import type { Node, NodeSettings } from "../node-types"
import { isNodeSettingsValid, NodeSettingsFields } from "./register-node-dialog"

type EditNodeDialogProps = {
  node: Node
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function EditNodeDialog({ node, open, onOpenChange }: EditNodeDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {/* Mounted only while open, so it starts from the Mac's current settings every time. */}
        {open ? <EditNodeForm node={node} onDone={() => onOpenChange(false)} /> : null}
      </DialogContent>
    </Dialog>
  )
}

function EditNodeForm({ node, onDone }: { node: Node; onDone: () => void }) {
  const updateNode = useUpdateNode()
  const [settings, setSettings] = useState<NodeSettings>({
    name: node.name,
    agent_url: node.agent_url,
    public_address: node.public_address,
    reserved_cpu_cores: node.reserved_cpu_cores,
    reserved_memory_in_gigabytes: node.reserved_memory_in_gigabytes,
    reserved_disk_in_gigabytes: node.reserved_disk_in_gigabytes,
  })

  function submitSettings(event: React.FormEvent) {
    event.preventDefault()
    updateNode.mutate(
      { nodeId: node.id, changes: settings },
      {
        onSuccess: (updatedNode) => {
          toast.success(`Saved ${updatedNode.name}.`)
          onDone()
        },
      }
    )
  }

  return (
    <form onSubmit={submitSettings} className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>Edit {node.name}</DialogTitle>
        <DialogDescription>Changes apply to new instances; running ones are not moved.</DialogDescription>
      </DialogHeader>
      <NodeSettingsFields settings={settings} onChange={setSettings} />
      {updateNode.error ? (
        <p role="alert" className="text-sm text-destructive">
          {updateNode.error.message}
        </p>
      ) : null}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={!isNodeSettingsValid(settings) || updateNode.isPending}>
          {updateNode.isPending ? "Saving…" : "Save"}
        </Button>
      </DialogFooter>
    </form>
  )
}
