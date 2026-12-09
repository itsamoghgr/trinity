"use client"

import { useState } from "react"
import { CheckIcon, CopyIcon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"

const SECONDS_TO_SHOW_COPIED = 2

type CopyButtonProps = {
  text: string
  /** What is being copied, for screen readers and the tooltip, for example "ssh command". */
  label: string
}

export function CopyButton({ text, label }: CopyButtonProps) {
  const [wasCopied, setWasCopied] = useState(false)

  async function copyToClipboard() {
    try {
      await navigator.clipboard.writeText(text)
      setWasCopied(true)
      setTimeout(() => setWasCopied(false), SECONDS_TO_SHOW_COPIED * 1000)
    } catch {
      toast.error("Could not copy. Select the text and copy it by hand.")
    }
  }

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          onClick={copyToClipboard}
          aria-label={`Copy ${label}`}
        >
          {wasCopied ? <CheckIcon /> : <CopyIcon />}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{wasCopied ? "Copied" : `Copy ${label}`}</TooltipContent>
    </Tooltip>
  )
}
