import type { Metadata } from "next"

import { InstanceDetails } from "@/features/instances/components/instance-details"

export const metadata: Metadata = { title: "Instance" }

export default async function InstancePage({ params }: PageProps<"/instances/[instanceId]">) {
  const { instanceId } = await params
  return <InstanceDetails instanceId={instanceId} />
}
