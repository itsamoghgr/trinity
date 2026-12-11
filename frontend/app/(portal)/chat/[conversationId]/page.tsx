import type { Metadata } from "next"

import { ChatView } from "@/features/conversations/components/chat-view"
import { ConversationList } from "@/features/conversations/components/conversation-list"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Chat" }

export default async function ConversationPage({ params }: PageProps<"/chat/[conversationId]">) {
  const { conversationId } = await params
  return (
    <RequirePermission permissionKey="language_models.use">
      <div className="flex h-[calc(100svh-8rem)] min-h-96 flex-col gap-4 lg:h-[calc(100svh-9rem)] lg:flex-row">
        {/* On a phone the list is a tap away (New chat and the side bar's Chat); the chat gets the screen. */}
        <ConversationList className="hidden lg:flex lg:w-64 lg:shrink-0" />
        <ChatView conversationId={conversationId} />
      </div>
    </RequirePermission>
  )
}
