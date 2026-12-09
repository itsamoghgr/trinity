"use client"

import { TerminalIcon } from "lucide-react"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

import type { Instance } from "../instance-types"

/** The name people type after `ssh`. The prefix keeps it apart from other hosts in their ~/.ssh/config. */
function shortNameOf(instance: Instance): string {
  return `trinity-${instance.name}`
}

type CommandBlockProps = {
  /** What it is, shown above the block and used by the copy button, for example "ssh command". */
  label: string
  text: string
}

/** A command or file entry, wrapped onto more lines when needed: never cut off with "…". */
function CommandBlock({ label, text }: CommandBlockProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <p className="text-xs text-muted-foreground">{label}</p>
      <div className="flex items-start gap-1 rounded-lg bg-muted/60 py-1 pr-1 pl-3">
        <pre className="min-w-0 flex-1 py-1.5 font-mono text-xs break-all whitespace-pre-wrap">{text}</pre>
        <CopyButton text={text} label={label} />
      </div>
    </div>
  )
}

type ConnectInstanceDialogProps = {
  instance: Instance
}

/** How to reach a running instance: the ssh command, a short name for ~/.ssh/config, and copying files. */
export function ConnectInstanceDialog({ instance }: ConnectInstanceDialogProps) {
  const { ssh_command: sshCommand, ssh_username: sshUsername, ssh_jump_host: sshJumpHost, ip_address: ipAddress } =
    instance
  if (!sshCommand || !sshUsername || !sshJumpHost || !ipAddress) {
    return null
  }
  const shortName = shortNameOf(instance)
  const sshConfigEntry = [
    `Host ${shortName}`,
    `    HostName ${ipAddress}`,
    `    User ${sshUsername}`,
    `    ProxyJump ${sshJumpHost}`,
  ].join("\n")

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
          <DialogDescription>
            Uses the SSH key you added in Settings › SSH keys. The connection passes through the Mac it
            runs on{instance.node_name ? ` (${instance.node_name})` : ""}.
          </DialogDescription>
        </DialogHeader>
        <Tabs defaultValue="command" className="gap-4">
          <TabsList className="w-full">
            <TabsTrigger value="command">Command</TabsTrigger>
            <TabsTrigger value="short-name">Short name</TabsTrigger>
            <TabsTrigger value="files">Copy files</TabsTrigger>
          </TabsList>

          <TabsContent value="command" className="flex flex-col gap-4">
            <CommandBlock label="ssh command" text={sshCommand} />
            <p className="text-xs text-muted-foreground">Paste it into a terminal on your computer.</p>
          </TabsContent>

          <TabsContent value="short-name" className="flex flex-col gap-4">
            <p className="text-sm text-muted-foreground">
              Add this once to <code className="font-mono text-xs">~/.ssh/config</code> on your computer. Then{" "}
              <code className="font-mono text-xs">ssh {shortName}</code> is enough, and VS Code&apos;s Remote-SSH
              lists the instance by that name.
            </p>
            <CommandBlock label="~/.ssh/config entry" text={sshConfigEntry} />
            <CommandBlock label="short ssh command" text={`ssh ${shortName}`} />
            <p className="text-xs text-muted-foreground">
              If the instance gets a new address after a restart, copy the entry again.
            </p>
          </TabsContent>

          <TabsContent value="files" className="flex flex-col gap-4">
            <CommandBlock
              label="copy a file to the instance"
              text={`scp -J ${sshJumpHost} ./file.txt ${sshUsername}@${ipAddress}:~/`}
            />
            <CommandBlock
              label="copy a file from the instance"
              text={`scp -J ${sshJumpHost} ${sshUsername}@${ipAddress}:~/file.txt .`}
            />
            <CommandBlock
              label="copy a whole folder (only what changed)"
              text={`rsync -av -e "ssh -J ${sshJumpHost}" ./my-folder/ ${sshUsername}@${ipAddress}:~/my-folder/`}
            />
            <p className="text-xs text-muted-foreground">
              With the short name in your ~/.ssh/config, this is simply{" "}
              <code className="font-mono">scp ./file.txt {shortName}:~/</code>
            </p>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  )
}
