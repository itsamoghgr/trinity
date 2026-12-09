"use client"

import { CopyButton } from "@/components/shared/copy-button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

import type { Instance } from "../instance-types"

/** An example port for a web app, used in the commands shown. */
const EXAMPLE_APP_PORT = 8080

/** The name people type after `ssh`. The prefix keeps it apart from other hosts in their ~/.ssh/config. */
function shortNameOf(instance: Instance): string {
  return `trinity-${instance.name}`
}

/** "mac-studio-1", or a description when the Mac was removed. */
function macNameOf(instance: Instance): string {
  return instance.node_name ?? "the Mac it runs on"
}

/** One sentence on which keys log in and from where. */
export function describeHowInstanceIsReached(instance: Instance): string {
  const keys = instance.is_shared_with_me
    ? "Uses your own SSH keys from Settings › SSH keys."
    : "Uses the SSH keys chosen for this instance."
  if (instance.instance_network === "bridged") {
    return `${keys} It has its own address on the office network${instance.ip_address ? `: ${instance.ip_address}` : ""}.`
  }
  return `${keys} It is on a private network inside ${macNameOf(instance)}, so you can connect only from ${macNameOf(instance)} itself.`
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

/**
 * How to reach a running instance: the ssh command, a short name for ~/.ssh/config, copying files
 * and opening a web app. On a bridged Mac the instance has its own address on the office network, so
 * this works from any computer there. On a private Mac it works only on that Mac itself: other computers
 * cannot reach the Mac's private network, and the page says so instead of showing something that fails.
 * Shown in the Connect dialog and on the instance's page. Shows nothing unless the instance is running.
 */
export function InstanceConnectionDetails({ instance }: { instance: Instance }) {
  const { ssh_command: sshCommand, ssh_username: sshUsername, ip_address: ipAddress } = instance
  if (!sshCommand || !sshUsername || !ipAddress) {
    return null
  }
  const isBridged = instance.instance_network === "bridged"
  const macName = macNameOf(instance)
  // Where the commands are run: any computer on the office network, or only the Mac itself.
  const whereToRun = isBridged ? "your computer" : `${macName} itself`
  const shortName = shortNameOf(instance)
  const sshConfigEntry = [`Host ${shortName}`, `    HostName ${ipAddress}`, `    User ${sshUsername}`].join("\n")
  const target = `${sshUsername}@${ipAddress}`

  return (
    <Tabs defaultValue="command" className="gap-4">
      <TabsList className="w-full">
        <TabsTrigger value="command">Command</TabsTrigger>
        <TabsTrigger value="short-name">Short name</TabsTrigger>
        <TabsTrigger value="files">Files</TabsTrigger>
        <TabsTrigger value="web-apps">Web apps</TabsTrigger>
      </TabsList>

      <TabsContent value="command" className="flex flex-col gap-4">
        <CommandBlock label={isBridged ? "ssh command" : `ssh command, only from ${macName} itself`} text={sshCommand} />
        <p className="text-xs text-muted-foreground">
          {isBridged
            ? "Paste it into a terminal on your computer."
            : `Paste it into a terminal on ${macName}. This instance is on a private network inside ${macName}: other computers cannot connect to it.`}
        </p>
      </TabsContent>

      <TabsContent value="short-name" className="flex flex-col gap-4">
        <p className="text-sm text-muted-foreground">
          Add this once to <code className="font-mono text-xs">~/.ssh/config</code> on {whereToRun}. Then{" "}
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
        {isBridged ? null : (
          <p className="text-sm text-muted-foreground">Run these on {macName} itself.</p>
        )}
        <CommandBlock label="copy a file to the instance" text={`scp ./file.txt ${target}:~/`} />
        <CommandBlock label="copy a file from the instance" text={`scp ${target}:~/file.txt .`} />
        <CommandBlock label="copy a whole folder (only what changed)" text={`rsync -av ./my-folder/ ${target}:~/my-folder/`} />
        <p className="text-xs text-muted-foreground">
          With the short name in your ~/.ssh/config, this is simply{" "}
          <code className="font-mono">scp ./file.txt {shortName}:~/</code>
        </p>
      </TabsContent>

      <TabsContent value="web-apps" className="flex flex-col gap-4">
        {isBridged ? (
          <>
            <p className="text-sm text-muted-foreground">
              Anyone on the office network can open an app running in this instance. Its firewall lets in
              only ssh until you open the app&apos;s port under <span className="font-medium">Network</span>{" "}
              on the instance&apos;s page. Then the app is at:
            </p>
            <CommandBlock label="the app's address (with your app's port)" text={`http://${ipAddress}:${EXAMPLE_APP_PORT}`} />
            <p className="text-xs text-muted-foreground">
              The app must listen on all addresses (0.0.0.0), not only on localhost.
            </p>
          </>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">
              This instance is on a private network inside {macName}, so only {macName} itself can open its
              apps. Other computers cannot reach them. On {macName}, the app is at:
            </p>
            <CommandBlock label="the app's address (with your app's port)" text={`http://${ipAddress}:${EXAMPLE_APP_PORT}`} />
            <p className="text-xs text-muted-foreground">
              The app must listen on all addresses (0.0.0.0), not only on localhost.
            </p>
          </>
        )}
      </TabsContent>
    </Tabs>
  )
}
