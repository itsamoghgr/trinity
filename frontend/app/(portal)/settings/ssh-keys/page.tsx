import type { Metadata } from "next"

import { SshKeyList } from "@/features/ssh-keys/components/ssh-key-list"

export const metadata: Metadata = { title: "SSH keys" }

export default function SshKeysSettingsPage() {
  return <SshKeyList />
}
