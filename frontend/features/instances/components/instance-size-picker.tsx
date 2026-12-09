"use client"

import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { cn } from "@/lib/utils"

import type { InstanceSize } from "../instance-types"

export type SizePresetName = "small" | "medium" | "large" | "custom"

export const SIZE_PRESETS: Record<Exclude<SizePresetName, "custom">, InstanceSize & { label: string }> = {
  small: { label: "Small", cpu_cores: 2, memory_in_gigabytes: 4, disk_in_gigabytes: 50 },
  medium: { label: "Medium", cpu_cores: 4, memory_in_gigabytes: 8, disk_in_gigabytes: 100 },
  large: { label: "Large", cpu_cores: 8, memory_in_gigabytes: 16, disk_in_gigabytes: 200 },
}

type InstanceSizePickerProps = {
  presetName: SizePresetName
  size: InstanceSize
  /** What is still free in the person's quota. Sizes bigger than this are greyed out. */
  remaining: InstanceSize
  minimumDiskInGigabytes: number
  onChange: (presetName: SizePresetName, size: InstanceSize) => void
}

export function fitsWithin(size: InstanceSize, remaining: InstanceSize): boolean {
  return (
    size.cpu_cores <= remaining.cpu_cores &&
    size.memory_in_gigabytes <= remaining.memory_in_gigabytes &&
    size.disk_in_gigabytes <= remaining.disk_in_gigabytes
  )
}

function describeSize(size: InstanceSize): string {
  return `${size.cpu_cores} CPU · ${size.memory_in_gigabytes} GB memory · ${size.disk_in_gigabytes} GB disk`
}

export function InstanceSizePicker({
  presetName,
  size,
  remaining,
  minimumDiskInGigabytes,
  onChange,
}: InstanceSizePickerProps) {
  function choosePreset(newPresetName: string) {
    const chosen = newPresetName as SizePresetName
    onChange(chosen, chosen === "custom" ? size : SIZE_PRESETS[chosen])
  }

  function changeCustomValue(field: keyof InstanceSize, value: string) {
    onChange("custom", { ...size, [field]: Number(value) })
  }

  return (
    <div className="flex flex-col gap-3">
      <RadioGroup value={presetName} onValueChange={choosePreset} className="grid gap-2">
        {Object.entries(SIZE_PRESETS).map(([name, preset]) => {
          const isAvailable = fitsWithin(preset, remaining) && preset.disk_in_gigabytes >= minimumDiskInGigabytes
          return (
            <Label
              key={name}
              htmlFor={`size-${name}`}
              className={cn(
                "flex cursor-pointer items-center gap-3 rounded-lg border p-3 has-data-[state=checked]:border-primary has-data-[state=checked]:bg-primary/5",
                !isAvailable && "cursor-not-allowed opacity-50"
              )}
            >
              <RadioGroupItem id={`size-${name}`} value={name} disabled={!isAvailable} />
              <div className="flex flex-1 flex-col gap-0.5">
                <span className="font-medium">{preset.label}</span>
                <span className="text-xs font-normal text-muted-foreground">{describeSize(preset)}</span>
              </div>
              {!isAvailable ? <span className="text-xs font-normal text-muted-foreground">Over your limit</span> : null}
            </Label>
          )
        })}
        <Label
          htmlFor="size-custom"
          className="flex cursor-pointer items-center gap-3 rounded-lg border p-3 has-data-[state=checked]:border-primary has-data-[state=checked]:bg-primary/5"
        >
          <RadioGroupItem id="size-custom" value="custom" />
          <span className="font-medium">Custom</span>
        </Label>
      </RadioGroup>
      {presetName === "custom" ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <NumberField id="custom-cpu" label="CPU cores" value={size.cpu_cores} minimum={1} onChange={(value) => changeCustomValue("cpu_cores", value)} />
          <NumberField id="custom-memory" label="Memory (GB)" value={size.memory_in_gigabytes} minimum={1} onChange={(value) => changeCustomValue("memory_in_gigabytes", value)} />
          <NumberField id="custom-disk" label="Disk (GB)" value={size.disk_in_gigabytes} minimum={minimumDiskInGigabytes} onChange={(value) => changeCustomValue("disk_in_gigabytes", value)} />
        </div>
      ) : null}
    </div>
  )
}

type NumberFieldProps = { id: string; label: string; value: number; minimum: number; onChange: (value: string) => void }

function NumberField({ id, label, value, minimum, onChange }: NumberFieldProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id} className="text-xs">
        {label}
      </Label>
      <Input id={id} type="number" min={minimum} value={value} onChange={(event) => onChange(event.target.value)} />
    </div>
  )
}
