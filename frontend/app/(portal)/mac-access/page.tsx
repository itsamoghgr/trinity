import type { Metadata } from "next"

import { MyMacAccess } from "@/features/mac-accounts/components/my-mac-access"

export const metadata: Metadata = { title: "Mac access" }

export default function MacAccessPage() {
  return <MyMacAccess />
}
