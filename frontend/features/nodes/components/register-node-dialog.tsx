"use client"

import { useState } from "react"
import { PlusIcon, RefreshCwIcon, TriangleAlertIcon } from "lucide-react"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

import { useJoinCode, useRegisterNode, useReplaceJoinCode } from "../node-hooks"
import type { NodeRegistration, NodeSettings } from "../node-types"

const NODE_NAME_PATTERN = /^[a-z][a-z0-9-]{0,49}$/

/** The backend's defaults: enough left free for macOS itself to run well. */
const NEW_NODE_SETTINGS: NodeSettings = {
  name: "",
  agent_url: "",
  public_address: "",
  reserved_cpu_cores: 2,
  reserved_memory_in_gigabytes: 8,
  reserved_disk_in_gigabytes: 50,
}

export function isNodeSettingsValid(settings: NodeSettings): boolean {
  return (
    NODE_NAME_PATTERN.test(settings.name) &&
    URL.canParse(settings.agent_url) &&
    settings.public_address.trim() !== ""
  )
}

/**
 * Shows the join code that setup-mac.sh node asks for, so each Mac adds itself.
 * Adding a Mac by hand (then showing its agent token once) stays available for unusual setups.
 */
export function RegisterNodeDialog() {
  const [open, setOpen] = useState(false)
  const [isAddingByHand, setIsAddingByHand] = useState(false)
  const [registration, setRegistration] = useState<NodeRegistration | null>(
    null
  )

  function changeOpen(isOpen: boolean) {
    setOpen(isOpen)
    if (!isOpen) {
      setRegistration(null)
      setIsAddingByHand(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogTrigger asChild>
        <Button>
          <PlusIcon /> Add Mac
        </Button>
      </DialogTrigger>
      <DialogContent
        className="sm:max-w-lg"
        // The token is shown only once: only the Done button closes this, not a stray click, Esc or the ×.
        showCloseButton={registration === null}
        onInteractOutside={(event) => registration && event.preventDefault()}
        onEscapeKeyDown={(event) => registration && event.preventDefault()}
      >
        {registration ? (
          <AgentTokenView
            registration={registration}
            onDone={() => changeOpen(false)}
          />
        ) : open && isAddingByHand ? (
          <RegisterNodeForm
            onCancel={() => setIsAddingByHand(false)}
            onRegistered={setRegistration}
          />
        ) : open ? (
          <JoinCodeView
            onAddByHand={() => setIsAddingByHand(true)}
            onDone={() => changeOpen(false)}
          />
        ) : null}
      </DialogContent>
    </Dialog>
  )
}

type JoinCodeViewProps = {
  onAddByHand: () => void
  onDone: () => void
}

function JoinCodeView({ onAddByHand, onDone }: JoinCodeViewProps) {
  const joinCode = useJoinCode({ enabled: true })
  const replaceJoinCode = useReplaceJoinCode()
  const [isConfirmingNewCode, setIsConfirmingNewCode] = useState(false)
  // The portal and the backend share one address, which is what the script asks for.
  const portalAddress = window.location.origin

  function makeNewCode() {
    replaceJoinCode.mutate(undefined, {
      onSuccess: () => setIsConfirmingNewCode(false),
    })
  }

  return (
    <div className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>Add Mac</DialogTitle>
        <DialogDescription>
          On the Mac, in the Trinity folder, run{" "}
          <code className="font-mono text-xs">
            bash setup/setup-mac.sh node
          </code>
          . It asks for these two values, then adds the Mac by itself. It
          shows up here within a minute.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-1.5">
        <p className="text-xs text-muted-foreground">Portal address</p>
        <div className="flex items-center gap-1 rounded-lg bg-muted/60 py-0.5 pr-0.5 pl-3">
          <code className="min-w-0 flex-1 truncate font-mono text-xs">
            {portalAddress}
          </code>
          <CopyButton text={portalAddress} label="portal address" />
        </div>
      </div>
      <div className="flex flex-col gap-1.5">
        <p className="text-xs text-muted-foreground">Join code</p>
        {joinCode.data ? (
          <div className="flex items-center gap-1 rounded-lg bg-muted/60 py-0.5 pr-0.5 pl-3">
            <code className="min-w-0 flex-1 truncate font-mono text-xs">
              {joinCode.data.code}
            </code>
            <CopyButton text={joinCode.data.code} label="join code" />
          </div>
        ) : joinCode.error ? (
          <p role="alert" className="text-sm text-destructive">
            {joinCode.error.message}
          </p>
        ) : (
          <div className="h-9 animate-pulse rounded-lg bg-muted/60" />
        )}
        <p className="text-xs text-muted-foreground">
          Anyone with this code can add a Mac, so share it like a password.
        </p>
      </div>
      {isConfirmingNewCode ? (
        <div className="flex flex-col gap-3 rounded-lg bg-amber-500/10 p-3 text-sm text-amber-800 dark:text-amber-300">
          <div className="flex items-start gap-3">
            <TriangleAlertIcon className="mt-0.5 size-4 shrink-0" />
            <p>
              The current code stops working. Macs that already joined keep
              working.
            </p>
          </div>
          {replaceJoinCode.error ? (
            <p role="alert" className="text-destructive">
              {replaceJoinCode.error.message}
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => setIsConfirmingNewCode(false)}
            >
              Keep this code
            </Button>
            <Button
              size="sm"
              onClick={makeNewCode}
              disabled={replaceJoinCode.isPending}
            >
              {replaceJoinCode.isPending ? "Making…" : "Make a new code"}
            </Button>
          </div>
        </div>
      ) : null}
      <DialogFooter className="sm:justify-between">
        <div className="flex gap-2">
          <Button variant="ghost" onClick={onAddByHand}>
            Add by hand
          </Button>
          {isConfirmingNewCode ? null : (
            <Button
              variant="ghost"
              onClick={() => setIsConfirmingNewCode(true)}
              disabled={!joinCode.data}
            >
              <RefreshCwIcon /> New code
            </Button>
          )}
        </div>
        <Button onClick={onDone}>Done</Button>
      </DialogFooter>
    </div>
  )
}

type RegisterNodeFormProps = {
  onCancel: () => void
  onRegistered: (registration: NodeRegistration) => void
}

function RegisterNodeForm({ onCancel, onRegistered }: RegisterNodeFormProps) {
  const registerNode = useRegisterNode()
  const [settings, setSettings] = useState<NodeSettings>(NEW_NODE_SETTINGS)

  function submitNode(event: React.FormEvent) {
    event.preventDefault()
    registerNode.mutate(settings, { onSuccess: onRegistered })
  }

  return (
    <form onSubmit={submitNode} className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>Add Mac by hand</DialogTitle>
        <DialogDescription>
          For when a Mac cannot use the join code. You get an id and a token
          to type into setup-mac.sh node.
        </DialogDescription>
      </DialogHeader>
      <NodeSettingsFields settings={settings} onChange={setSettings} />
      {registerNode.error ? (
        <p role="alert" className="text-sm text-destructive">
          {registerNode.error.message}
        </p>
      ) : null}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>
          Back
        </Button>
        <Button
          type="submit"
          disabled={!isNodeSettingsValid(settings) || registerNode.isPending}
        >
          {registerNode.isPending ? "Adding…" : "Add Mac"}
        </Button>
      </DialogFooter>
    </form>
  )
}

function AgentTokenView({
  registration,
  onDone,
}: {
  registration: NodeRegistration
  onDone: () => void
}) {
  return (
    <div className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>{registration.node.name} added</DialogTitle>
        <DialogDescription>
          On that Mac, in the Trinity folder, run{" "}
          <code className="font-mono text-xs">
            bash setup/setup-mac.sh node
          </code>
          , press Enter when it asks for a join code, then paste these two
          values. They let the Mac report to Trinity.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-1.5">
        <p className="text-xs text-muted-foreground">Mac id</p>
        <div className="flex items-center gap-1 rounded-lg bg-muted/60 py-0.5 pr-0.5 pl-3">
          <code className="min-w-0 flex-1 truncate font-mono text-xs">
            {registration.node.id}
          </code>
          <CopyButton text={registration.node.id} label="Mac id" />
        </div>
      </div>
      <div className="flex flex-col gap-1.5">
        <p className="text-xs text-muted-foreground">Agent token</p>
        <div className="flex items-center gap-1 rounded-lg bg-muted/60 py-0.5 pr-0.5 pl-3">
          <code className="min-w-0 flex-1 truncate font-mono text-xs">
            {registration.agent_token}
          </code>
          <CopyButton text={registration.agent_token} label="agent token" />
        </div>
      </div>
      <div className="flex items-start gap-3 rounded-lg bg-amber-500/10 p-3 text-sm text-amber-800 dark:text-amber-300">
        <TriangleAlertIcon className="mt-0.5 size-4 shrink-0" />
        <p>This is the only time the token is shown. Copy both now.</p>
      </div>
      <DialogFooter>
        <Button onClick={onDone}>Done</Button>
      </DialogFooter>
    </div>
  )
}

type NodeSettingsFieldsProps = {
  settings: NodeSettings
  onChange: (settings: NodeSettings) => void
}

/** The fields for a Mac, shared by the Add and Edit dialogs. */
export function NodeSettingsFields({
  settings,
  onChange,
}: NodeSettingsFieldsProps) {
  const isNameValid =
    settings.name === "" || NODE_NAME_PATTERN.test(settings.name)

  function changeText(
    field: "name" | "agent_url" | "public_address",
    value: string
  ) {
    onChange({ ...settings, [field]: value })
  }

  function changeNumber(
    field:
      | "reserved_cpu_cores"
      | "reserved_memory_in_gigabytes"
      | "reserved_disk_in_gigabytes",
    value: string
  ) {
    onChange({
      ...settings,
      [field]: Math.max(0, Number.parseInt(value, 10) || 0),
    })
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <Label htmlFor="node-name">Name</Label>
        <Input
          id="node-name"
          value={settings.name}
          onChange={(event) =>
            changeText("name", event.target.value.toLowerCase())
          }
          placeholder="mac-studio-1"
          maxLength={50}
          aria-invalid={!isNameValid}
          spellCheck={false}
          className="font-mono"
          autoFocus
        />
        <p
          className={
            isNameValid
              ? "text-xs text-muted-foreground"
              : "text-xs text-destructive"
          }
        >
          Starts with a letter; only lowercase letters, numbers and dashes.
        </p>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="node-agent-url">Node-agent address</Label>
        <Input
          id="node-agent-url"
          value={settings.agent_url}
          onChange={(event) =>
            changeText("agent_url", event.target.value.trim())
          }
          placeholder="http://192.168.1.20:7070"
          spellCheck={false}
          className="font-mono"
        />
        <p className="text-xs text-muted-foreground">
          Where Trinity reaches the node-agent on this Mac.
        </p>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="node-public-address">Address for ssh</Label>
        <Input
          id="node-public-address"
          value={settings.public_address}
          onChange={(event) => changeText("public_address", event.target.value)}
          placeholder="mac-studio-1.office.local"
          spellCheck={false}
          className="font-mono"
        />
        <p className="text-xs text-muted-foreground">
          The host name or IP people use in their ssh command.
        </p>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">
          Kept free for macOS
        </legend>
        <div className="grid grid-cols-3 gap-3">
          <div className="flex flex-col gap-1.5">
            <Label
              htmlFor="node-reserved-cpu"
              className="text-xs text-muted-foreground"
            >
              CPU cores
            </Label>
            <Input
              id="node-reserved-cpu"
              type="number"
              min={0}
              value={settings.reserved_cpu_cores}
              onChange={(event) =>
                changeNumber("reserved_cpu_cores", event.target.value)
              }
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label
              htmlFor="node-reserved-memory"
              className="text-xs text-muted-foreground"
            >
              Memory (GB)
            </Label>
            <Input
              id="node-reserved-memory"
              type="number"
              min={0}
              value={settings.reserved_memory_in_gigabytes}
              onChange={(event) =>
                changeNumber("reserved_memory_in_gigabytes", event.target.value)
              }
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label
              htmlFor="node-reserved-disk"
              className="text-xs text-muted-foreground"
            >
              Disk (GB)
            </Label>
            <Input
              id="node-reserved-disk"
              type="number"
              min={0}
              value={settings.reserved_disk_in_gigabytes}
              onChange={(event) =>
                changeNumber("reserved_disk_in_gigabytes", event.target.value)
              }
            />
          </div>
        </div>
      </fieldset>
    </div>
  )
}
