"use client"

import { useState } from "react"
import { ExternalLinkIcon, LockIcon, XIcon } from "lucide-react"
import { toast } from "sonner"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

import { useCloseInstancePort, useInstancePermissions, useOpenInstancePort } from "../instance-hooks"
import type { Instance } from "../instance-types"

const SSH_PORT = 22
const MAXIMUM_OPEN_PORTS = 20

/** A whole number from 1 to 65535, or null. */
function readPortNumber(text: string): number | null {
  if (!/^\d{1,5}$/.test(text.trim())) {
    return null
  }
  const port = Number(text.trim())
  return port >= 1 && port <= 65535 ? port : null
}

/**
 * Which ports others on the office network may reach. On a bridged Mac the instance has its own address and
 * a firewall that lets in only ssh; the owner opens more ports here. On a private Mac nobody else can reach it.
 */
export function InstanceNetworkCard({ instance }: { instance: Instance }) {
  if (instance.instance_network === null) {
    return null
  }
  if (instance.instance_network === "private") {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Network</CardTitle>
          <CardDescription>
            This instance is on a private network inside {instance.node_name ?? "its Mac"}, so others cannot open
            the apps in it. You can reach one from your own computer with the port-forward command under Connect ›
            Web apps.
          </CardDescription>
        </CardHeader>
      </Card>
    )
  }
  return <BridgedNetworkCard instance={instance} />
}

function BridgedNetworkCard({ instance }: { instance: Instance }) {
  const { canChangePorts } = useInstancePermissions(instance)
  const openPort = useOpenInstancePort()
  const closePort = useCloseInstancePort()
  const [portText, setPortText] = useState("")
  const [portName, setPortName] = useState("")

  const typedPort = readPortNumber(portText)
  const isTypedPortTaken =
    typedPort === SSH_PORT || instance.open_ports.some((openedPort) => openedPort.port === typedPort)
  const hasRoomForMore = instance.open_ports.length < MAXIMUM_OPEN_PORTS
  const canSubmit = typedPort !== null && !isTypedPortTaken && hasRoomForMore && !openPort.isPending
  const appAddress = (port: number) => (instance.ip_address ? `http://${instance.ip_address}:${port}` : null)

  function submitPort(event: React.FormEvent) {
    event.preventDefault()
    if (typedPort === null) {
      return
    }
    openPort.mutate(
      { instanceId: instance.id, port: typedPort, name: portName },
      {
        onSuccess: () => {
          toast.success(
            instance.status === "running"
              ? `Port ${typedPort} is opening. It is reachable within a few seconds.`
              : `Port ${typedPort} opens when the instance starts.`
          )
          setPortText("")
          setPortName("")
        },
      }
    )
  }

  function close(port: number) {
    closePort.mutate(
      { instanceId: instance.id, port },
      {
        onSuccess: () => toast.success(`Port ${port} is closing.`),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Network</CardTitle>
        <CardDescription>
          Ports anyone on the office network can reach
          {instance.ip_address ? (
            <>
              {" "}
              at <span className="font-mono">{instance.ip_address}</span>
            </>
          ) : null}
          . Everything else is blocked by the instance&apos;s firewall.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <ul className="flex flex-col divide-y rounded-lg border">
          <li className="flex items-center gap-3 px-3 py-2.5">
            <span className="w-14 shrink-0 font-mono text-sm font-medium tabular-nums">{SSH_PORT}</span>
            <span className="min-w-0 flex-1 text-sm text-muted-foreground">ssh</span>
            <span className="flex items-center gap-1 text-xs text-muted-foreground">
              <LockIcon className="size-3" /> Always open
            </span>
          </li>
          {instance.open_ports.map((openedPort) => {
            const address = appAddress(openedPort.port)
            return (
              <li key={openedPort.port} className="flex items-center gap-3 px-3 py-2">
                <span className="w-14 shrink-0 font-mono text-sm font-medium tabular-nums">{openedPort.port}</span>
                <span className="flex min-w-0 flex-1 flex-col">
                  {openedPort.name ? <span className="truncate text-sm">{openedPort.name}</span> : null}
                  {address && instance.status === "running" ? (
                    <a
                      href={address}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1 truncate font-mono text-xs text-muted-foreground underline-offset-4 hover:underline"
                    >
                      {address} <ExternalLinkIcon className="size-3 shrink-0" />
                    </a>
                  ) : (
                    <span className="text-xs text-muted-foreground">Reachable while the instance runs</span>
                  )}
                </span>
                {address ? <CopyButton text={address} label={`address of port ${openedPort.port}`} /> : null}
                {canChangePorts ? (
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Close port ${openedPort.port}`}
                    title="Close this port"
                    disabled={closePort.isPending}
                    onClick={() => close(openedPort.port)}
                  >
                    <XIcon />
                  </Button>
                ) : null}
              </li>
            )
          })}
        </ul>

        {canChangePorts ? (
          <form onSubmit={submitPort} className="flex flex-col gap-2">
            <div className="flex flex-wrap items-end gap-2">
              <div className="flex w-28 flex-col gap-1.5">
                <Label htmlFor="open-port-number">Port</Label>
                <Input
                  id="open-port-number"
                  value={portText}
                  onChange={(event) => setPortText(event.target.value)}
                  placeholder="8080"
                  inputMode="numeric"
                  autoComplete="off"
                  className="font-mono"
                  aria-invalid={portText !== "" && (typedPort === null || isTypedPortTaken)}
                />
              </div>
              <div className="flex min-w-40 flex-1 flex-col gap-1.5">
                <Label htmlFor="open-port-name">Name (optional)</Label>
                <Input
                  id="open-port-name"
                  value={portName}
                  onChange={(event) => setPortName(event.target.value)}
                  placeholder="web app"
                  maxLength={40}
                  autoComplete="off"
                />
              </div>
              <Button type="submit" disabled={!canSubmit}>
                {openPort.isPending ? "Opening…" : "Open port"}
              </Button>
            </div>
            {portText !== "" && typedPort === null ? (
              <p className="text-xs text-destructive">A port is a number from 1 to 65535.</p>
            ) : isTypedPortTaken ? (
              <p className="text-xs text-destructive">Port {typedPort} is already open.</p>
            ) : !hasRoomForMore ? (
              <p className="text-xs text-destructive">At most {MAXIMUM_OPEN_PORTS} ports can be open. Close one first.</p>
            ) : null}
            {openPort.error ? (
              <p role="alert" className="text-sm text-destructive">
                {openPort.error.message}
              </p>
            ) : null}
          </form>
        ) : null}

        <p className="text-xs text-muted-foreground">
          The app must listen on all addresses (<code className="font-mono">0.0.0.0</code>), not only on
          localhost. Only TCP ports can be opened.
        </p>
      </CardContent>
    </Card>
  )
}
