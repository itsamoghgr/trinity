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

/** An example port for a web app, used in the commands shown. */
const EXAMPLE_APP_PORT = 8080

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

/**
 * How to reach a running instance: the ssh command, a short name for ~/.ssh/config, copying files
 * and opening a web app. On a bridged Mac the instance has its own address and everything goes
 * straight to it; on a private Mac it goes through the Mac's trinity-jump account (ssh -J).
 */
export function ConnectInstanceDialog({ instance }: ConnectInstanceDialogProps) {
  const { ssh_command: sshCommand, ssh_username: sshUsername, ssh_jump_host: sshJumpHost, ip_address: ipAddress } =
    instance
  if (!sshCommand || !sshUsername || !ipAddress) {
    return null
  }
  const isReachedDirectly = sshJumpHost === null
  const shortName = shortNameOf(instance)
  const sshConfigEntry = [
    `Host ${shortName}`,
    `    HostName ${ipAddress}`,
    `    User ${sshUsername}`,
    ...(isReachedDirectly ? [] : [`    ProxyJump ${sshJumpHost}`]),
  ].join("\n")
  // scp and rsync need the jump host spelled out unless the ~/.ssh/config entry is used.
  const scpJumpOption = isReachedDirectly ? "" : `-J ${sshJumpHost} `
  const rsyncSshOption = isReachedDirectly ? "" : `-e "ssh -J ${sshJumpHost}" `
  const target = `${sshUsername}@${ipAddress}`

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
            Uses the SSH key you added in Settings › SSH keys.{" "}
            {isReachedDirectly
              ? `It has its own address on the network: ${ipAddress}.`
              : `The connection passes through the Mac it runs on${instance.node_name ? ` (${instance.node_name})` : ""}.`}
          </DialogDescription>
        </DialogHeader>
        <Tabs defaultValue="command" className="gap-4">
          <TabsList className="w-full">
            <TabsTrigger value="command">Command</TabsTrigger>
            <TabsTrigger value="short-name">Short name</TabsTrigger>
            <TabsTrigger value="files">Files</TabsTrigger>
            <TabsTrigger value="web-apps">Web apps</TabsTrigger>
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
            <CommandBlock label="copy a file to the instance" text={`scp ${scpJumpOption}./file.txt ${target}:~/`} />
            <CommandBlock label="copy a file from the instance" text={`scp ${scpJumpOption}${target}:~/file.txt .`} />
            <CommandBlock
              label="copy a whole folder (only what changed)"
              text={`rsync -av ${rsyncSshOption}./my-folder/ ${target}:~/my-folder/`}
            />
            <p className="text-xs text-muted-foreground">
              With the short name in your ~/.ssh/config, this is simply{" "}
              <code className="font-mono">scp ./file.txt {shortName}:~/</code>
            </p>
          </TabsContent>

          <TabsContent value="web-apps" className="flex flex-col gap-4">
            {isReachedDirectly ? (
              <>
                <p className="text-sm text-muted-foreground">
                  Anyone on the office network can open an app running in this instance. Its firewall lets in
                  only ssh until you open the app&apos;s port, so run this inside the instance (with your
                  app&apos;s port):
                </p>
                <CommandBlock label="open a port (inside the instance)" text={`sudo ufw allow ${EXAMPLE_APP_PORT}`} />
                <CommandBlock label="the app's address" text={`http://${ipAddress}:${EXAMPLE_APP_PORT}`} />
                <CommandBlock label="close the port again" text={`sudo ufw delete allow ${EXAMPLE_APP_PORT}`} />
                <p className="text-xs text-muted-foreground">
                  The app must listen on all addresses (0.0.0.0), not only on localhost.
                </p>
              </>
            ) : (
              <>
                <p className="text-sm text-muted-foreground">
                  This instance is on its Mac&apos;s private network, so others cannot open its apps. You can
                  reach one from your own computer through ssh: this connects port {EXAMPLE_APP_PORT} on your
                  computer to port {EXAMPLE_APP_PORT} in the instance while it runs.
                </p>
                <CommandBlock
                  label="forward the app's port"
                  text={`ssh -N -L ${EXAMPLE_APP_PORT}:localhost:${EXAMPLE_APP_PORT} ${scpJumpOption}${target}`}
                />
                <CommandBlock label="then open" text={`http://localhost:${EXAMPLE_APP_PORT}`} />
              </>
            )}
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  )
}
