"use client"

import { useState } from "react"
import { PlusIcon } from "lucide-react"
import { toast } from "sonner"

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

import { useAddLanguageModel, useCheckLanguageModel } from "../language-model-hooks"
import { LanguageModelCheckResult } from "./language-model-check-result"

/**
 * Paste a Hugging Face model, check it, then add it. Adding checks again on the server, so a model
 * that changed in between is still refused if it is no longer safe.
 */
export function AddLanguageModelDialog() {
  const [open, setOpen] = useState(false)
  const [pastedRepository, setPastedRepository] = useState("")
  const checkLanguageModel = useCheckLanguageModel()
  const addLanguageModel = useAddLanguageModel()
  const check = checkLanguageModel.data
  // The result belongs to what was checked; typing something else asks for a new check.
  const isCheckCurrent = check !== undefined && checkLanguageModel.variables === pastedRepository.trim()

  function changeOpen(isOpen: boolean) {
    setOpen(isOpen)
    if (!isOpen) {
      setPastedRepository("")
      checkLanguageModel.reset()
      addLanguageModel.reset()
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault()
    if (!isCheckCurrent) {
      addLanguageModel.reset()
      checkLanguageModel.mutate(pastedRepository.trim())
      return
    }
    addLanguageModel.mutate(check.hugging_face_repository, {
      onSuccess: (languageModel) => {
        toast.success(`${languageModel.hugging_face_repository} was added to the library.`)
        changeOpen(false)
      },
    })
  }

  const isBusy = checkLanguageModel.isPending || addLanguageModel.isPending
  const canAdd = isCheckCurrent && check.can_be_added

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogTrigger asChild>
        <Button>
          <PlusIcon /> Add model
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <form onSubmit={submit} className="flex flex-col gap-5">
          <DialogHeader>
            <DialogTitle>Add a model from Hugging Face</DialogTitle>
            <DialogDescription>
              Trinity runs models in MLX format, such as those on huggingface.co/mlx-community. It checks the model is
              safe and fits on the Macs before adding it.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-2">
            <Label htmlFor="hugging-face-repository">Model name or address</Label>
            <Input
              id="hugging-face-repository"
              value={pastedRepository}
              onChange={(event) => setPastedRepository(event.target.value)}
              placeholder="mlx-community/Qwen3-4B-4bit"
              className="font-mono text-sm"
              spellCheck={false}
              autoComplete="off"
              maxLength={300}
              required
              autoFocus
            />
          </div>
          {isCheckCurrent ? <LanguageModelCheckResult check={check} /> : null}
          {checkLanguageModel.error ? (
            <p role="alert" className="text-sm text-destructive">
              {checkLanguageModel.error.message}
            </p>
          ) : null}
          {addLanguageModel.error ? (
            <p role="alert" className="text-sm text-destructive">
              {addLanguageModel.error.message}
            </p>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => changeOpen(false)}>
              Cancel
            </Button>
            {canAdd ? (
              <Button type="submit" disabled={isBusy}>
                {addLanguageModel.isPending ? "Adding…" : "Add to library"}
              </Button>
            ) : (
              <Button type="submit" disabled={isBusy || pastedRepository.trim() === ""}>
                {checkLanguageModel.isPending ? "Checking…" : "Check model"}
              </Button>
            )}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
