"use client";

import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { KnowledgeGraph } from "@/components/graph/KnowledgeGraph";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { GraphPayload } from "@/types";

export default function GlobalGraphPage() {
  const [graph, setGraph] = useState<GraphPayload>({
    nodes: [],
    edges: [],
    pending_proposals_count: 0,
  });

  const loadGraph = useCallback(async () => {
    const data = await api.getGlobalGraph();
    setGraph(data);
  }, []);

  useEffect(() => {
    loadGraph().catch(() => {});
  }, [loadGraph]);

  return (
    <AppShell>
      <div className="flex h-full flex-col">
        <div className="flex items-center justify-between border-b border-[#e5e5e5] px-6 py-3.5 bg-white">
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-[#171717]">
              Global knowledge graph
            </h1>
            <p className="text-xs text-[#737373]">
              Cross-document concepts, discoveries, open questions, and source-backed relationships.
              Double-click any document node to collapse or expand its concepts.
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={loadGraph}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        </div>

        <div className="flex-1 min-h-0">
          <KnowledgeGraph graph={graph} onRefresh={loadGraph} />
        </div>
      </div>
    </AppShell>
  );
}
