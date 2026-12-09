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

/**
 * The older way of copying, for pages opened over plain http on an IP address (http://172.26.194.50):
 * browsers only offer navigator.clipboard on https and on localhost. The text is put in a hidden
 * text box next to the button, so it stays inside an open dialog, which would take the focus back.
 */
function copyWithHiddenTextBox(text: string, nextTo: HTMLElement): boolean {
  const hiddenTextBox = document.createElement("textarea")
  hiddenTextBox.value = text
  hiddenTextBox.setAttribute("readonly", "")
  hiddenTextBox.style.position = "fixed"
  hiddenTextBox.style.opacity = "0"
  hiddenTextBox.style.pointerEvents = "none"
  const container = nextTo.parentElement ?? document.body
  container.appendChild(hiddenTextBox)
  hiddenTextBox.select()
  try {
    // Deprecated, but the only way without https; every browser still supports it.
    return document.execCommand("copy")
  } finally {
    container.removeChild(hiddenTextBox)
    nextTo.focus()
  }
}

export function CopyButton({ text, label }: CopyButtonProps) {
  const [wasCopied, setWasCopied] = useState(false)

  async function copyToClipboard(event: React.MouseEvent<HTMLButtonElement>) {
    const button = event.currentTarget
    let isCopied = false
    if (window.isSecureContext && navigator.clipboard) {
      isCopied = await navigator.clipboard.writeText(text).then(
        () => true,
        () => false
      )
    }
    if (!isCopied) {
      isCopied = copyWithHiddenTextBox(text, button)
    }
    if (isCopied) {
      setWasCopied(true)
      setTimeout(() => setWasCopied(false), SECONDS_TO_SHOW_COPIED * 1000)
    } else {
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
          className={wasCopied ? "bg-running/12 text-running hover:bg-running/12 hover:text-running" : undefined}
        >
          {/* The tick pops in, so it is clear the click worked. */}
          {wasCopied ? <CheckIcon className="animate-pop" /> : <CopyIcon />}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{wasCopied ? "Copied" : `Copy ${label}`}</TooltipContent>
    </Tooltip>
  )
}
