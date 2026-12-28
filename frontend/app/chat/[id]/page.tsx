"use client";

import React from "react";
import { useParams } from "next/navigation";

import { AppShell } from "@/components/layout/AppShell";
import { ChatWorkspace } from "@/components/chat/ChatWorkspace";

export default function ChatPage() {
  const params = useParams<{ id: string }>();
  const conversationId = params.id;

  return (
    <AppShell>
      <ChatWorkspace conversationId={conversationId} />
    </AppShell>
  );
}
