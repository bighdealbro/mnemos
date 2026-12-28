"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, FileText, Lightbulb, MessageSquare, Network, Plus } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import type {
  ActivityDay,
  Conversation,
  DocumentItem,
  GraphPayload,
  TimelineEvent,
} from "@/types";

export default function WorkspacePage() {
  const router = useRouter();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [graph, setGraph] = useState<GraphPayload | null>(null);
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [activity, setActivity] = useState<ActivityDay[]>([]);

  useEffect(() => {
    Promise.all([
      api.listConversations(),
      api.listDocuments(),
      api.getGlobalGraph(),
      api.getTimeline(),
      api.getActivityHeatmap(),
    ])
      .then(([convs, docs, g, tl, act]) => {
        setConversations(convs);
        setDocuments(docs);
        setGraph(g);
        setTimeline(tl);
        setActivity(act);
      })
      .catch(() => {});
  }, []);

  const handleStartConversation = async () => {
    const conv = await api.createConversation("Untitled conversation");
    router.push(`/chat/${conv.id}`);
  };

  const intensityClass = (count: number) => {
    if (count === 0) return "bg-[#f0f0f0]";
    if (count === 1) return "bg-[#d4d4d4]";
    if (count <= 3) return "bg-[#737373]";
    return "bg-[#171717]";
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl px-6 py-8 space-y-8">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#e5e5e5] pb-5">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-[#171717]">
              Personal knowledge space
            </h1>
            <p className="mt-1 text-sm text-[#737373]">
              Documents are sources of knowledge. Conversations produce understanding. The graph connects both.
            </p>
          </div>
          <div className="flex gap-2">
            <Link href="/documents">
              <Button variant="secondary" size="md">
                Upload sources
              </Button>
            </Link>
            <Button onClick={handleStartConversation} size="md">
              <Plus className="h-4 w-4" />
              New conversation
            </Button>
          </div>
        </div>

        {/* Summary Stats */}
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {[
            { label: "Documents", value: documents.length, icon: FileText, href: "/documents" },
            { label: "Conversations", value: conversations.length, icon: MessageSquare, href: "/workspace" },
            { label: "Graph nodes", value: graph?.nodes.length ?? 0, icon: Network, href: "/graph" },
            {
              label: "Pending proposals",
              value: graph?.pending_proposals_count ?? 0,
              icon: Lightbulb,
              href: "/graph",
            },
          ].map((stat) => {
            const Icon = stat.icon;
            return (
              <Link
                key={stat.label}
                href={stat.href}
                className="rounded-lg border border-[#e5e5e5] bg-white p-4 hover:bg-[#fafafa] transition-colors"
              >
                <div className="flex items-center justify-between text-[#737373]">
                  <span className="text-xs">{stat.label}</span>
                  <Icon className="h-4 w-4" />
                </div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-[#171717]">
                  {stat.value}
                </div>
              </Link>
            );
          })}
        </div>

        {/* Discovery Heatmap */}
        <div className="rounded-lg border border-[#e5e5e5] bg-white p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-medium text-[#171717]">Discovery heatmap</h2>
              <p className="text-xs text-[#737373]">
                Days on which you uploaded sources, consolidated nodes, or saved memories (last 12 weeks)
              </p>
            </div>
            <div className="flex items-center gap-1 text-[10px] text-[#737373]">
              <span>Less</span>
              <span className="h-2.5 w-2.5 rounded-xs bg-[#f0f0f0]" />
              <span className="h-2.5 w-2.5 rounded-xs bg-[#d4d4d4]" />
              <span className="h-2.5 w-2.5 rounded-xs bg-[#737373]" />
              <span className="h-2.5 w-2.5 rounded-xs bg-[#171717]" />
              <span>More</span>
            </div>
          </div>
          <div className="grid grid-flow-col grid-rows-7 gap-1.5 overflow-x-auto py-1">
            {activity.map((day) => (
              <div
                key={day.date}
                title={`${day.date}: ${day.count} knowledge actions`}
                className={`h-3.5 w-3.5 rounded-xs ${intensityClass(day.count)}`}
              />
            ))}
          </div>
        </div>

        {/* Recent Conversations & Knowledge Timeline */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-lg border border-[#e5e5e5] bg-white p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium text-[#171717]">Recent conversations</h2>
              <button
                onClick={handleStartConversation}
                className="text-xs text-[#737373] hover:text-[#171717]"
              >
                + Start new
              </button>
            </div>
            {conversations.length === 0 ? (
              <p className="text-xs text-[#737373] py-6">
                Start a conversation to ask questions across your uploaded reading library.
              </p>
            ) : (
              <div className="divide-y divide-[#e5e5e5]">
                {conversations.slice(0, 6).map((conv) => (
                  <Link
                    key={conv.id}
                    href={`/chat/${conv.id}`}
                    className="flex items-center justify-between py-3 hover:bg-[#fafafa] px-2 -mx-2 rounded"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium text-[#171717]">
                        {conv.title}
                      </div>
                      <div className="truncate text-xs text-[#737373]">
                        {conv.summary || `${conv.message_count} messages`}
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-[#737373]" />
                  </Link>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-lg border border-[#e5e5e5] bg-white p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium text-[#171717]">Knowledge timeline</h2>
              <Link href="/insights" className="text-xs text-[#737373] hover:text-[#171717]">
                View all
              </Link>
            </div>
            {timeline.length === 0 ? (
              <p className="text-xs text-[#737373] py-6">
                Your chronology of uploads, discovered concepts, and saved insights will appear here.
              </p>
            ) : (
              <div className="space-y-3">
                {timeline.slice(0, 7).map((ev) => (
                  <div key={`${ev.kind}-${ev.id}`} className="flex items-start gap-3">
                    <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-[#171717]" />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-xs font-medium text-[#171717]">
                          {ev.title}
                        </span>
                        <Badge variant={ev.status === "proposed" ? "accent" : "muted"}>
                          {ev.kind}
                        </Badge>
                      </div>
                      <p className="text-[11px] text-[#737373]">
                        {ev.subtitle} · {new Date(ev.timestamp).toLocaleDateString()}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
