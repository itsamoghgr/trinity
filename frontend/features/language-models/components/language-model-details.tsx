"use client"

import { useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { ArrowLeftIcon, ExternalLinkIcon, SearchXIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { CopyButton } from "@/components/shared/copy-button"
import { EmptyState } from "@/components/shared/empty-state"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { gatewayBaseUrl } from "@/features/api-keys/api-key-hooks"
import { useLanguageModelLoads } from "@/features/inference/inference-hooks"
import type { LanguageModelLoad } from "@/features/inference/inference-types"

import {
  describeSize,
  describeToolSupport,
  formatContextLength,
  isLanguageModelNotFound,
  listModelDetails,
  useLanguageModel,
  useRemoveLanguageModel,
} from "../language-model-hooks"
import type { LanguageModel } from "../language-model-types"
import { LanguageModelCopies } from "./language-model-copies"
import { LanguageModelLoadControls } from "./language-model-load-controls"

function formatDateTime(timestamp: string): string {
  return new Date(timestamp).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
}

type LanguageModelDetailsProps = {
  languageModelId: string
  /** The speed card, from the inference feature, placed by the page under "On the Macs". */
  speedCard: React.ReactNode
}

/**
 * Everything about one model on its own page: whether it is loaded (with Load and Unload), where it is on
 * the Macs, how fast it answers, how to use it from code, and its facts. Follows downloads and loading live.
 */
export function LanguageModelDetails({ languageModelId, speedCard }: LanguageModelDetailsProps) {
  const { data: languageModel, isPending, error } = useLanguageModel(languageModelId)
  const { data: loads } = useLanguageModelLoads()

  if (isPending) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-20 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    )
  }
  if (isLanguageModelNotFound(error)) {
    return (
      <EmptyState
        icon={SearchXIcon}
        title="Model not found"
        description="It was removed from the library, or the address is wrong."
        action={
          <Button asChild variant="outline">
            <Link href="/models">
              <ArrowLeftIcon /> All models
            </Link>
          </Button>
        }
      />
    )
  }
  if (error || !languageModel) {
    return <p className="text-sm text-destructive">{error?.message ?? "Could not load the model."}</p>
  }

  const load = loads?.find((candidate) => candidate.language_model_id === languageModel.id)

  return (
    <>
      <ModelHeader languageModel={languageModel} />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex min-w-0 flex-col gap-6">
          <Card>
            <CardHeader>
              <CardTitle>On the Macs</CardTitle>
              <CardDescription>
                Every Mac that runs language models keeps its own copy: the first downloads it from Hugging Face,
                the others copy it from there over Thunderbolt.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <LanguageModelCopies copies={languageModel.copies} detailed />
            </CardContent>
          </Card>
          {speedCard}
          <UseFromCodeCard languageModel={languageModel} />
        </div>
        <div className="flex min-w-0 flex-col gap-6">
          <LoadCard load={load} />
          <AboutCard languageModel={languageModel} />
        </div>
      </div>
    </>
  )
}

/** Name, where it comes from, whether it is loaded (with Load or Unload), and Remove. */
function ModelHeader({ languageModel }: { languageModel: LanguageModel }) {
  const router = useRouter()
  const [isConfirmOpen, setIsConfirmOpen] = useState(false)
  const removeLanguageModel = useRemoveLanguageModel()
  const [organisation, modelName] = languageModel.hugging_face_repository.split("/")

  function confirmRemove() {
    removeLanguageModel.mutate(languageModel.id, {
      onSuccess: () => {
        toast.success(`${languageModel.hugging_face_repository} was removed from the library.`)
        router.push("/models")
      },
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <div className="flex flex-col gap-4">
      <Link
        href="/models"
        className="flex w-fit items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-3.5" /> All models
      </Link>
      <div className="flex flex-wrap items-start gap-x-6 gap-y-4">
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <h1 className="text-[34px] leading-tight font-bold tracking-[-0.025em] break-all">{modelName}</h1>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <a
              href={`https://huggingface.co/${languageModel.hugging_face_repository}`}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
            >
              {organisation} on Hugging Face <ExternalLinkIcon className="size-3" aria-hidden />
            </a>
            <ul className="flex flex-wrap gap-1" aria-label="Details">
              {listModelDetails(languageModel).map((detail) => (
                <li key={detail} className="rounded-md bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                  {detail}
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <LanguageModelLoadControls languageModel={languageModel} layout="row" />
          {languageModel.can_be_removed_by_me ? (
            <>
              <Button variant="outline" size="sm" onClick={() => setIsConfirmOpen(true)} disabled={removeLanguageModel.isPending}>
                <Trash2Icon /> Remove
              </Button>
              <ConfirmDialog
                open={isConfirmOpen}
                onOpenChange={setIsConfirmOpen}
                title={`Remove ${modelName}?`}
                description="It leaves the library, so nobody can chat with it or use it through the API, and the Macs delete their copies. It can be added again later."
                confirmLabel="Remove model"
                onConfirm={confirmRemove}
                isDestructive
              />
            </>
          ) : null}
        </div>
      </div>
    </div>
  )
}

/** "Split by layers over Thunderbolt 5", in plain words, from exo's terms. */
function describeSplit(load: LanguageModelLoad): string {
  if (load.shares.length <= 1) {
    return "On one Mac"
  }
  const how = load.sharding === "Tensor" ? "Every layer shared across the Macs" : "Split by layers across the Macs"
  const over = load.instance_kind === "MlxJaccl" ? "over Thunderbolt 5" : "over the network"
  return `${how}, ${over}`
}

/** Where the model sits in memory while it is loaded; otherwise how it gets loaded. */
function LoadCard({ load }: { load: LanguageModelLoad | undefined }) {
  if (!load) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>In memory</CardTitle>
          <CardDescription>
            Not loaded. It loads by itself on the first chat or API request, which then waits for it, or with Load.
          </CardDescription>
        </CardHeader>
      </Card>
    )
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>In memory</CardTitle>
        <CardDescription>{describeSplit(load)}.</CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col divide-y">
          {load.shares.map((share) => (
            <Detail key={share.node_id} label={share.node_name} value={`${share.memory_in_gigabytes} GB`} />
          ))}
          <Detail label="Loaded by" value={load.loaded_by_full_name ?? "Trinity"} />
          <Detail label="Loaded" value={formatDateTime(load.loaded_at)} />
          <Detail label="Last used" value={formatDateTime(load.last_used_at)} />
        </dl>
      </CardContent>
    </Card>
  )
}

function Detail({ label, value, isCode = false }: { label: string; value: string; isCode?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2 first:pt-0 last:pb-0">
      <dt className="shrink-0 text-sm text-muted-foreground">{label}</dt>
      <dd className={isCode ? "min-w-0 truncate text-right font-mono text-sm" : "min-w-0 text-right text-sm break-words"} title={value}>
        {value}
      </dd>
    </div>
  )
}

/** The facts the library checked when the model was added. */
function AboutCard({ languageModel }: { languageModel: LanguageModel }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>About</CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col divide-y">
          <Detail label="Architecture" value={languageModel.architecture} />
          <Detail
            label="Quantization"
            value={languageModel.quantization_bits ? `${languageModel.quantization_bits}-bit` : "Not quantized"}
          />
          <Detail
            label="Longest conversation"
            value={
              languageModel.context_length
                ? `${formatContextLength(languageModel.context_length)} tokens`
                : "Not stated"
            }
          />
          <Detail label="Download" value={describeSize(languageModel.weights_size_in_bytes)} />
          <Detail label="Memory when loaded" value={`About ${languageModel.estimated_memory_in_gigabytes} GB`} />
          <Detail label="License" value={languageModel.license ?? "Not stated"} />
          <Detail label="Gated" value={languageModel.is_gated ? "Yes, needs Trinity's Hugging Face token" : "No"} />
          <Detail label="Tools" value={describeToolSupport(languageModel.supports_tools)} />
          <Detail label="Revision" value={languageModel.revision.slice(0, 12)} isCode />
          <Detail label="Added by" value={languageModel.added_by_full_name ?? "Someone who left"} />
          <Detail label="Added" value={formatDateTime(languageModel.created_at)} />
        </dl>
      </CardContent>
    </Card>
  )
}

/** A request that works as it is, with this portal's address and this model's name; only the key is missing. */
function UseFromCodeCard({ languageModel }: { languageModel: LanguageModel }) {
  const command = [
    `curl ${gatewayBaseUrl()}/chat/completions \\`,
    `  -H "Authorization: Bearer $TRINITY_API_KEY" \\`,
    `  -H "Content-Type: application/json" \\`,
    `  -d '{"model": "${languageModel.hugging_face_repository}", "messages": [{"role": "user", "content": "Hello"}]}'`,
  ].join("\n")
  return (
    <Card>
      <CardHeader>
        <CardTitle>Use it from code</CardTitle>
        <CardDescription>
          Any tool that talks to OpenAI&rsquo;s API works: set its base URL to{" "}
          <code className="font-mono text-foreground">{gatewayBaseUrl()}</code> and the model to its name. Make a
          key under{" "}
          <Link href="/developer/api-keys" className="underline underline-offset-4">
            API keys
          </Link>
          .
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="overflow-hidden rounded-xl border bg-muted/40">
          <div className="flex items-center justify-between border-b py-1 pr-1 pl-3 text-xs text-muted-foreground">
            <span>curl</span>
            <CopyButton text={command} label="curl command" />
          </div>
          <pre className="overflow-x-auto p-3 font-mono text-[0.8125rem] leading-relaxed">
            <code>{command}</code>
          </pre>
        </div>
      </CardContent>
    </Card>
  )
}
