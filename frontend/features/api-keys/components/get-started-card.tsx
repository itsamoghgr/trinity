"use client"

import { useState } from "react"
import Link from "next/link"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useLanguageModelLoads } from "@/features/inference/inference-hooks"
import { useLanguageModels } from "@/features/language-models/language-model-hooks"

import { gatewayBaseUrl } from "../api-key-hooks"

type ExampleLanguage = "curl" | "python" | "javascript"

function exampleCode(language: ExampleLanguage, baseUrl: string, model: string): string {
  if (language === "curl") {
    return `curl ${baseUrl}/chat/completions \\
  -H "Authorization: Bearer $TRINITY_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "${model}",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'`
  }
  if (language === "python") {
    return `# pip install openai
import os
from openai import OpenAI

client = OpenAI(base_url="${baseUrl}", api_key=os.environ["TRINITY_API_KEY"])

answer = client.chat.completions.create(
    model="${model}",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(answer.choices[0].message.content)`
  }
  return `// npm install openai
import OpenAI from "openai"

const client = new OpenAI({ baseURL: "${baseUrl}", apiKey: process.env.TRINITY_API_KEY })

const answer = await client.chat.completions.create({
  model: "${model}",
  messages: [{ role: "user", content: "Hello!" }],
})
console.log(answer.choices[0].message.content)`
}

/** How to call the models from a program: Trinity answers like OpenAI's API, so OpenAI's SDKs and tools work. */
export function GetStartedCard() {
  const [language, setLanguage] = useState<ExampleLanguage>("python")
  const { data: languageModels } = useLanguageModels()
  const { data: loads } = useLanguageModelLoads()
  const baseUrl = gatewayBaseUrl()
  const loadedIds = new Set(loads?.filter((load) => load.state === "ready").map((load) => load.language_model_id))
  // The example uses a model that answers at once, if one is loaded.
  const exampleModel =
    languageModels?.find((languageModel) => loadedIds.has(languageModel.id))?.hugging_face_repository ??
    languageModels?.[0]?.hugging_face_repository ??
    "mlx-community/Qwen3-4B-4bit"
  const code = exampleCode(language, baseUrl, exampleModel)

  return (
    <>
      <Card className="gap-0 py-0">
        <CardHeader className="border-b py-4">
          <CardTitle>Use the models from your own programs</CardTitle>
          <CardDescription>
            Trinity answers like OpenAI&rsquo;s API, so editors, scripts and SDKs made for OpenAI work with it. The
            models run on Trinity&rsquo;s Macs; nothing leaves the office.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-6 py-6">
          <ol className="flex flex-col gap-6">
            <Step number={1} title="Create an API key">
              <p className="text-sm text-muted-foreground">
                Each key works as you and its requests count as your usage. Keep it out of code you share.
              </p>
              <Button asChild size="sm" variant="outline" className="w-fit">
                <Link href="/developer/api-keys">Create API key</Link>
              </Button>
            </Step>
            <Step number={2} title="Point your program at Trinity">
              <div className="flex items-center gap-2 rounded-lg border bg-muted/40 p-2 pl-3">
                <span className="shrink-0 text-xs text-muted-foreground">Base URL</span>
                <code className="min-w-0 flex-1 truncate font-mono text-sm">{baseUrl}</code>
                <CopyButton text={baseUrl} label="base URL" />
              </div>
            </Step>
            <Step number={3} title="Send a request">
              <div className="overflow-hidden rounded-xl border bg-muted/40">
                <div className="flex items-center justify-between border-b py-1 pr-1 pl-1">
                  <Tabs value={language} onValueChange={(value) => setLanguage(value as ExampleLanguage)}>
                    <TabsList className="h-8 bg-transparent">
                      <TabsTrigger value="python">Python</TabsTrigger>
                      <TabsTrigger value="javascript">JavaScript</TabsTrigger>
                      <TabsTrigger value="curl">curl</TabsTrigger>
                    </TabsList>
                  </Tabs>
                  <CopyButton text={code} label="example" />
                </div>
                <pre className="overflow-x-auto p-4 font-mono text-[0.8125rem] leading-relaxed">
                  <code>{code}</code>
                </pre>
              </div>
              <p className="text-sm text-muted-foreground">
                Set <code className="rounded bg-muted px-1 font-mono text-foreground">TRINITY_API_KEY</code> to your key
                first. Add <code className="rounded bg-muted px-1 font-mono text-foreground">stream=True</code> to get
                the answer as it is written.
              </p>
            </Step>
          </ol>
        </CardContent>
      </Card>

      <Card className="gap-0 py-0">
        <CardHeader className="border-b py-4">
          <CardTitle>Good to know</CardTitle>
        </CardHeader>
        <CardContent className="py-5">
          <dl className="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-[12rem_1fr]">
            <dt className="font-medium">Endpoints</dt>
            <dd className="text-muted-foreground">
              <code className="font-mono text-foreground">POST /v1/chat/completions</code> and{" "}
              <code className="font-mono text-foreground">GET /v1/models</code>.
            </dd>
            <dt className="font-medium">Model names</dt>
            <dd className="text-muted-foreground">
              The full name on the Models page, for example{" "}
              <code className="font-mono text-foreground">{exampleModel}</code>.
            </dd>
            <dt className="font-medium">A model that is not loaded</dt>
            <dd className="text-muted-foreground">
              Loads on the first request, which waits for it: up to a few minutes. Set your client&rsquo;s timeout to 10
              minutes.
            </dd>
            <dt className="font-medium">When the Macs are full</dt>
            <dd className="text-muted-foreground">
              The answer is 503 with Retry-After: 60. Try again later, or ask whoever has instances or models running to
              stop one.
            </dd>
          </dl>
        </CardContent>
      </Card>
    </>
  )
}

function Step({ number, title, children }: { number: number; title: string; children: React.ReactNode }) {
  return (
    <li className="grid grid-cols-[1.75rem_1fr] gap-x-3">
      <span
        className="flex size-7 items-center justify-center rounded-full bg-primary/10 text-sm font-semibold text-primary tabular-nums"
        aria-hidden
      >
        {number}
      </span>
      <div className="flex min-w-0 flex-col gap-3 pt-0.5">
        <h2 className="font-medium">{title}</h2>
        {children}
      </div>
    </li>
  )
}
