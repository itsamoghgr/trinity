import type { Metadata } from "next"

import { InstanceTable } from "@/features/instances/components/instance-table"

export const metadata: Metadata = { title: "Instances" }

export default function InstancesPage() {
  return <InstanceTable />
}
