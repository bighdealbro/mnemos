"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, Lightbulb, Trash2, X } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import type { GraphNodeItem, TimelineEvent } from "@/types";

export default function InsightsPage() {
  const [nodes, setNodes] = useState<GraphNodeItem[]>([]);
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);

  const loadData = useCallback(async () => {
    const [g, tl] = await Promise.all([api.getGlobalGraph(), api.getTimeline()]);
    setNodes(
      g.nodes.filter((n) =>
        ["discovery", "personal_learning", "question"].includes(n.node_type)
      )
    );
    setTimeline(tl);
  }, []);

  useEffect(() => {
    loadData().catch(() => {});
  }, [loadData]);

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl px-6 py-8 space-y-8">
        <div className="border-b border-[#e5e5e5] pb-4">
          <h1 className="text-xl font-semibold tracking-tight text-[#171717]">
            Saved insights &amp; discoveries
          </h1>
          <p className="mt-1 text-xs text-[#737373]">
            Syntheses, personal reflections, and open questions consolidated across your reading.
          </p>
        </div>

        <div className="space-y-3">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-[#737373]">
            Discoveries &amp; Questions ({nodes.length})
          </h2>

          {nodes.length === 0 ? (
            <div className="rounded-lg border border-[#e5e5e5] bg-[#fafafa] p-8 text-center text-xs text-[#737373]">
              No discoveries saved yet. Save insights directly from chat responses or accept proposed
              cross-document syntheses on the graph.
            </div>
          ) : (
            <div className="space-y-3">
              {nodes.map((node) => (
                <div
                  key={node.id}
                  className="rounded-lg border border-[#e5e5e5] bg-white p-4 space-y-2"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <Lightbulb className="h-4 w-4 text-[#737373]" />
                        <span className="text-sm font-medium text-[#171717]">
                          {node.label}
                        </span>
                        <Badge>{node.node_type.replace("_", " ")}</Badge>
                        <Badge variant={node.status === "proposed" ? "accent" : "muted"}>
                          {node.status}
                        </Badge>
                      </div>
                      <p className="text-xs leading-relaxed text-[#525252]">
                        {node.description}
                      </p>
                    </div>

                    <div className="flex shrink-0 gap-1.5">
                      {node.status === "proposed" && (
                        <>
                          <Button
                            size="sm"
                            variant="accent"
                            onClick={async () => {
                              await api.acceptProposal(node.id);
                              await loadData();
                            }}
                          >
                            <Check className="h-3.5 w-3.5" />
                            Accept
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={async () => {
                              await api.rejectProposal(node.id);
                              await loadData();
                            }}
                          >
                            <X className="h-3.5 w-3.5" />
                          </Button>
                        </>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          await api.deleteNode(node.id);
                          await loadData();
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-3">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-[#737373]">
            Chronological Knowledge Timeline
          </h2>
          <div className="divide-y divide-[#e5e5e5] rounded-lg border border-[#e5e5e5] bg-white">
            {timeline.length === 0 ? (
              <p className="p-6 text-xs text-[#737373]">No timeline events yet.</p>
            ) : (
              timeline.map((ev) => (
                <div key={`${ev.kind}-${ev.id}`} className="flex items-center justify-between p-3.5">
                  <div>
                    <div className="text-xs font-medium text-[#171717]">{ev.title}</div>
                    <div className="text-[11px] text-[#737373]">{ev.subtitle}</div>
                  </div>
                  <div className="text-[11px] text-[#737373]">
                    {new Date(ev.timestamp).toLocaleDateString()}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
