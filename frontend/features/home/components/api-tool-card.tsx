"use client"

import Link from "next/link"
import { CodeIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { useMyApiKeys } from "@/features/api-keys/api-key-hooks"

import { ToolCard } from "./tool-card"

function describeLastUse(lastUsedAt: string | null): string {
  if (lastUsedAt === null) {
    return "never used"
  }
  return `used ${new Date(lastUsedAt).toLocaleDateString(undefined, { day: "numeric", month: "short" })}`
}

/** My API keys for using the models from code (it works like OpenAI's API). */
export function ApiToolCard() {
  const { data: apiKeys } = useMyApiKeys()

  return (
    <ToolCard
      title="API"
      href="/developer"
      icon={CodeIcon}
      summary={
        apiKeys === undefined
          ? undefined
          : apiKeys.length === 0
            ? "Use the models from your own code, the same way as OpenAI's API."
            : `${apiKeys.length} API ${apiKeys.length === 1 ? "key" : "keys"}`
      }
    >
      {apiKeys && apiKeys.length > 0 ? (
        <ul className="flex flex-col divide-y rounded-lg bg-muted/50">
          {apiKeys.slice(0, 3).map((apiKey) => (
            <li key={apiKey.id} className="flex items-baseline gap-3 px-3 py-2 text-sm">
              <span className="min-w-0 flex-1 truncate">{apiKey.name}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{describeLastUse(apiKey.last_used_at)}</span>
            </li>
          ))}
        </ul>
      ) : apiKeys ? (
        <Button asChild size="sm" variant="outline" className="self-start">
          <Link href="/developer/api-keys">Make a key</Link>
        </Button>
      ) : null}
    </ToolCard>
  )
}
