"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  Edge,
  MarkerType,
  Node,
  NodeProps,
  ReactFlow,
  useEdgesState,
  useNodesState,
} from "@xyflow/react";
import {
  forceCenter,
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  SimulationLinkDatum,
  SimulationNodeDatum,
} from "d3-force";
import {
  Check,
  FileText,
  Filter,
  HelpCircle,
  Lightbulb,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";

import { api } from "@/lib/api";
import type {
  GraphEdgeItem,
  GraphNodeItem,
  GraphPayload,
  NodeEvidenceItem,
  NodeType,
  RelationshipType,
} from "@/types";
import { Button } from "@/components/ui/button";
import { Badge, Input, Textarea } from "@/components/ui/primitives";

interface SimNode extends SimulationNodeDatum {
  id: string;
}

interface SimLink extends SimulationLinkDatum<SimNode> {
  source: string | SimNode;
  target: string | SimNode;
}

interface CustomNodeData extends Record<string, unknown> {
  item: GraphNodeItem;
  highlighted: boolean;
  dimmed: boolean;
  collapsed: boolean;
}

const NODE_TYPE_LABELS: Record<NodeType, string> = {
  document: "Document",
  concept: "Concept",
  discovery: "Discovery",
  personal_learning: "Personal learning",
  question: "Open question",
};

function EditorialGraphNode({ data, selected }: NodeProps<Node<CustomNodeData>>) {
  const { item, highlighted, dimmed, collapsed } = data;
  const isProposed = item.status === "proposed";

  // Distinct minimalist shapes & visual hierarchy per node type
  const shapeClasses: Record<NodeType, string> = {
    document: "rounded-md border-2 bg-[#171717] text-white border-[#171717] min-w-[160px]",
    concept: "rounded-full border bg-white text-[#171717] border-[#d4d4d4]",
    discovery: "rounded-lg border bg-[#f5f5f5] text-[#171717] border-[#a3a3a3]",
    personal_learning: "rounded-md border border-dashed bg-white text-[#171717] border-[#525252]",
    question: "rounded-xl border bg-[#fafafa] text-[#171717] border-[#737373]",
  };

  const scalePadding =
    item.node_type === "document" || item.degree >= 4 ? "px-3.5 py-2" : "px-3 py-1.5";

  return (
    <div
      className={`relative max-w-[220px] transition-all select-none ${shapeClasses[item.node_type]} ${scalePadding} ${
        selected || highlighted
          ? "ring-2 ring-[#2563eb] ring-offset-2"
          : isProposed
            ? "border-dashed border-[#2563eb]"
            : ""
      } ${dimmed ? "opacity-25" : "opacity-100"}`}
    >
      <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider opacity-70 mb-0.5">
        {item.node_type === "document" && <FileText className="h-3 w-3" />}
        {item.node_type === "discovery" && <Sparkles className="h-3 w-3" />}
        {item.node_type === "personal_learning" && <Lightbulb className="h-3 w-3" />}
        {item.node_type === "question" && <HelpCircle className="h-3 w-3" />}
        <span>{item.node_type.replace("_", " ")}</span>
        {isProposed && (
          <span className="ml-auto rounded bg-blue-100 px-1 text-[9px] font-semibold text-[#2563eb]">
            proposed
          </span>
        )}
      </div>
      <div className="text-xs font-medium leading-snug line-clamp-2">{item.label}</div>
      {collapsed && (
        <div className="mt-1 text-[10px] opacity-75">Branch collapsed (double-click)</div>
      )}
    </div>
  );
}

const nodeTypes = { editorial: EditorialGraphNode };

function computeForceLayout(
  rawNodes: GraphNodeItem[],
  rawEdges: GraphEdgeItem[]
): Map<string, { x: number; y: number }> {
  const positions = new Map<string, { x: number; y: number }>();
  if (rawNodes.length === 0) return positions;

  const simNodes: SimNode[] = rawNodes.map((n, idx) => ({
    id: n.id,
    x: n.position_x ?? Math.cos((idx / Math.max(1, rawNodes.length)) * Math.PI * 2) * 200,
    y: n.position_y ?? Math.sin((idx / Math.max(1, rawNodes.length)) * Math.PI * 2) * 160,
  }));

  const idSet = new Set(rawNodes.map((n) => n.id));
  const simLinks: SimLink[] = rawEdges
    .filter((e) => idSet.has(e.source_node_id) && idSet.has(e.target_node_id))
    .map((e) => ({ source: e.source_node_id, target: e.target_node_id }));

  const simulation = forceSimulation(simNodes)
    .force("link", forceLink<SimNode, SimLink>(simLinks).id((d) => d.id).distance(170))
    .force("charge", forceManyBody().strength(-360))
    .force("collide", forceCollide(95))
    .force("center", forceCenter(360, 260))
    .stop();

  for (let i = 0; i < 120; i += 1) {
    simulation.tick();
  }

  for (const n of simNodes) {
    const original = rawNodes.find((item) => item.id === n.id);
    positions.set(n.id, {
      x: original?.position_x ?? Math.round(n.x ?? 0),
      y: original?.position_y ?? Math.round(n.y ?? 0),
    });
  }
  return positions;
}

interface Props {
  graph: GraphPayload;
  conversationId?: string;
  onRefresh: () => Promise<void> | void;
  compact?: boolean;
}

export function KnowledgeGraph({ graph, conversationId, onRefresh, compact = false }: Props) {
  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState<NodeType | "all">("all");
  const [collapsedDocs, setCollapsedDocs] = useState<Set<string>>(new Set());
  const [selectedNode, setSelectedNode] = useState<GraphNodeItem | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdgeItem | null>(null);
  const [evidence, setEvidence] = useState<NodeEvidenceItem[]>([]);
  const [loadingEvidence, setLoadingEvidence] = useState(false);

  // Quick add node modal state
  const [showAddNode, setShowAddNode] = useState(false);
  const [newLabel, setNewLabel] = useState("");
  const [newType, setNewType] = useState<NodeType>("personal_learning");
  const [newDescription, setNewDescription] = useState("");
  const [connectTargetId, setConnectTargetId] = useState("");
  const [connectRel, setConnectRel] = useState<RelationshipType>("INSPIRED_BY");

  const visibleData = useMemo(() => {
    // Hide concept nodes attached exclusively to collapsed document branches
    const hiddenNodeIds = new Set<string>();
    if (collapsedDocs.size > 0) {
      for (const node of graph.nodes) {
        if (node.node_type !== "document" && node.document_id && collapsedDocs.has(node.document_id)) {
          hiddenNodeIds.add(node.id);
        }
      }
    }

    const filteredNodes = graph.nodes.filter((n) => {
      if (hiddenNodeIds.has(n.id)) return false;
      if (typeFilter !== "all" && n.node_type !== typeFilter) return false;
      return true;
    });

    const visibleIds = new Set(filteredNodes.map((n) => n.id));
    const filteredEdges = graph.edges.filter(
      (e) => visibleIds.has(e.source_node_id) && visibleIds.has(e.target_node_id)
    );

    // Highlight matching nodes and their 1-hop neighborhood on search
    const q = searchQuery.trim().toLowerCase();
    const matchedIds = new Set<string>();
    if (q) {
      for (const n of filteredNodes) {
        if (n.label.toLowerCase().includes(q) || n.description.toLowerCase().includes(q)) {
          matchedIds.add(n.id);
        }
      }
      for (const e of filteredEdges) {
        if (matchedIds.has(e.source_node_id)) matchedIds.add(e.target_node_id);
        if (matchedIds.has(e.target_node_id)) matchedIds.add(e.source_node_id);
      }
    }

    const positions = computeForceLayout(filteredNodes, filteredEdges);

    const rfNodes: Node<CustomNodeData>[] = filteredNodes.map((item) => ({
      id: item.id,
      type: "editorial",
      position: positions.get(item.id) || { x: 0, y: 0 },
      data: {
        item,
        highlighted: Boolean(q && matchedIds.has(item.id)),
        dimmed: Boolean(q && !matchedIds.has(item.id)),
        collapsed: Boolean(item.document_id && collapsedDocs.has(item.document_id) && item.node_type === "document"),
      },
    }));

    const rfEdges: Edge[] = filteredEdges.map((edge) => {
      const isProposed = edge.status === "proposed";
      return {
        id: edge.id,
        source: edge.source_node_id,
        target: edge.target_node_id,
        label: edge.relationship_type,
        animated: isProposed,
        style: {
          stroke: isProposed ? "#2563eb" : "#a3a3a3",
          strokeWidth: Math.max(1.2, edge.confidence * 2.4),
          strokeDasharray: isProposed ? "5 4" : undefined,
        },
        labelStyle: { fontSize: 10, fill: "#525252", fontWeight: 500 },
        labelBgStyle: { fill: "#ffffff", fillOpacity: 0.9 },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: isProposed ? "#2563eb" : "#a3a3a3",
          width: 14,
          height: 14,
        },
        data: { item: edge },
      };
    });

    return { rfNodes, rfEdges };
  }, [graph, typeFilter, collapsedDocs, searchQuery]);

  const [nodes, setNodes, onNodesChange] = useNodesState(visibleData.rfNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(visibleData.rfEdges);

  useEffect(() => {
    setNodes(visibleData.rfNodes);
    setEdges(visibleData.rfEdges);
  }, [visibleData, setNodes, setEdges]);

  const inspectNode = useCallback(async (nodeItem: GraphNodeItem) => {
    setSelectedEdge(null);
    setSelectedNode(nodeItem);
    setLoadingEvidence(true);
    try {
      const ev = await api.getNodeEvidence(nodeItem.id);
      setEvidence(ev);
    } catch {
      setEvidence([]);
    } finally {
      setLoadingEvidence(false);
    }
  }, []);

  const handleNodeDragStop = async (
    _evt: React.MouseEvent | MouseEvent | TouchEvent,
    node: Node<CustomNodeData>
  ) => {
    try {
      await api.updateNode(node.id, {
        position_x: Math.round(node.position.x),
        position_y: Math.round(node.position.y),
      });
    } catch {
      // non-blocking position save
    }
  };

  const handleNodeDoubleClick = (_evt: React.MouseEvent, node: Node<CustomNodeData>) => {
    const item = node.data.item;
    if (item.node_type === "document" && item.document_id) {
      setCollapsedDocs((prev) => {
        const next = new Set(prev);
        if (next.has(item.document_id!)) next.delete(item.document_id!);
        else next.add(item.document_id!);
        return next;
      });
    }
  };

  const handleProposalAction = async (id: string, accept: boolean) => {
    if (accept) await api.acceptProposal(id);
    else await api.rejectProposal(id);
    setSelectedNode(null);
    setSelectedEdge(null);
    await onRefresh();
  };

  const handleCreateManualNode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newLabel.trim()) return;
    await api.createNode({
      conversation_id: conversationId,
      node_type: newType,
      label: newLabel.trim(),
      description: newDescription.trim(),
      origin: "user_authored",
      connect_to_node_id: connectTargetId || undefined,
      relationship_type: connectTargetId ? connectRel : undefined,
    });
    setNewLabel("");
    setNewDescription("");
    setConnectTargetId("");
    setShowAddNode(false);
    await onRefresh();
  };

  return (
    <div className="flex h-full flex-col bg-white">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-2 border-b border-[#e5e5e5] px-3 py-2 bg-[#fafafa]">
        <div className="relative flex-1 min-w-[160px]">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#737373]" />
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Highlight concept..."
            className="h-8 w-full rounded-md border border-[#e5e5e5] bg-white pl-8 pr-2.5 text-xs focus:border-[#171717] focus:outline-none"
          />
        </div>

        <div className="flex items-center gap-1">
          <Filter className="h-3.5 w-3.5 text-[#737373]" />
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value as NodeType | "all")}
            className="h-8 rounded-md border border-[#e5e5e5] bg-white px-2 text-xs text-[#171717] focus:border-[#171717] focus:outline-none"
          >
            <option value="all">All nodes ({graph.nodes.length})</option>
            {(Object.keys(NODE_TYPE_LABELS) as NodeType[]).map((t) => (
              <option key={t} value={t}>
                {NODE_TYPE_LABELS[t]}
              </option>
            ))}
          </select>
        </div>

        <Button
          size="sm"
          variant="secondary"
          onClick={() => setShowAddNode((v) => !v)}
        >
          <Plus className="h-3.5 w-3.5" />
          Add node
        </Button>

        {graph.pending_proposals_count > 0 && (
          <Badge variant="accent">
            {graph.pending_proposals_count} proposed
          </Badge>
        )}
      </div>

      {/* Inline manual node creation drawer */}
      {showAddNode && (
        <form
          onSubmit={handleCreateManualNode}
          className="border-b border-[#e5e5e5] bg-[#fafafa] p-3 space-y-2"
        >
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <Input
              placeholder="Node label (e.g., Stoic resilience)"
              value={newLabel}
              onChange={(e) => setNewLabel(e.target.value)}
              required
            />
            <select
              value={newType}
              onChange={(e) => setNewType(e.target.value as NodeType)}
              className="h-9 rounded-md border border-[#e5e5e5] bg-white px-2.5 text-xs"
            >
              <option value="personal_learning">Personal learning</option>
              <option value="concept">Concept</option>
              <option value="discovery">Discovery</option>
              <option value="question">Open question</option>
            </select>
            <select
              value={connectTargetId}
              onChange={(e) => setConnectTargetId(e.target.value)}
              className="h-9 rounded-md border border-[#e5e5e5] bg-white px-2.5 text-xs"
            >
              <option value="">Connect to node (optional)</option>
              {graph.nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.label}
                </option>
              ))}
            </select>
          </div>
          {connectTargetId && (
            <select
              value={connectRel}
              onChange={(e) => setConnectRel(e.target.value as RelationshipType)}
              className="h-8 rounded-md border border-[#e5e5e5] bg-white px-2.5 text-xs"
            >
              {[
                "INSPIRED_BY",
                "RELATED_TO",
                "SUPPORTS",
                "CONTRADICTS",
                "EXTENDS",
                "SYNTHESIZES",
                "RAISES_QUESTION",
              ].map((rel) => (
                <option key={rel} value={rel}>
                  {rel}
                </option>
              ))}
            </select>
          )}
          <Textarea
            rows={2}
            placeholder="Your interpretation, synthesis, or question..."
            value={newDescription}
            onChange={(e) => setNewDescription(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => setShowAddNode(false)}
            >
              Cancel
            </Button>
            <Button type="submit" size="sm">
              Save to graph
            </Button>
          </div>
        </form>
      )}

      {/* Main Canvas + Evidence Inspector */}
      <div className="relative flex flex-1 min-h-[360px] overflow-hidden">
        <div className="flex-1 h-full">
          {graph.nodes.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center p-8 text-center">
              <p className="text-sm font-medium text-[#171717]">No knowledge nodes yet</p>
              <p className="mt-1 max-w-xs text-xs text-[#737373]">
                Upload documents or save insights from chat to watch your knowledge network take shape.
              </p>
            </div>
          ) : (
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeClick={(_e, node) => inspectNode(node.data.item)}
              onNodeDoubleClick={handleNodeDoubleClick}
              onNodeDragStop={handleNodeDragStop}
              onEdgeClick={(_e, edge) => {
                setSelectedNode(null);
                const found = graph.edges.find((item) => item.id === edge.id) || null;
                setSelectedEdge(found);
              }}
              fitView
              proOptions={{ hideAttribution: true }}
            >
              <Background color="#e5e5e5" gap={20} size={1} />
              <Controls showInteractive={false} />
            </ReactFlow>
          )}
        </div>

        {/* Evidence Explorer Side Panel */}
        {(selectedNode || selectedEdge) && (
          <div
            className={`${
              compact ? "w-72" : "w-80"
            } shrink-0 border-l border-[#e5e5e5] bg-white p-4 overflow-y-auto`}
          >
            <div className="flex items-start justify-between gap-2 pb-3 border-b border-[#e5e5e5]">
              <div>
                <div className="text-[10px] uppercase tracking-widest text-[#737373]">
                  {selectedNode
                    ? `${selectedNode.node_type.replace("_", " ")} · ${selectedNode.origin.replace("_", " ")}`
                    : `Relationship · ${selectedEdge?.relationship_type}`}
                </div>
                <h4 className="mt-0.5 text-sm font-semibold text-[#171717]">
                  {selectedNode ? selectedNode.label : selectedEdge?.relationship_type}
                </h4>
              </div>
              <button
                onClick={() => {
                  setSelectedNode(null);
                  setSelectedEdge(null);
                }}
                className="text-[#737373] hover:text-[#171717]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {selectedNode && (
              <div className="mt-3 space-y-4">
                <div className="flex items-center gap-2">
                  <Badge variant={selectedNode.status === "proposed" ? "accent" : "default"}>
                    {selectedNode.status}
                  </Badge>
                  <span className="text-[11px] text-[#737373]">
                    Confidence {(selectedNode.confidence * 100).toFixed(0)}%
                  </span>
                </div>

                <p className="text-xs leading-relaxed text-[#404040]">
                  {selectedNode.description || "No description provided."}
                </p>

                {selectedNode.status === "proposed" && (
                  <div className="flex gap-2 rounded-md border border-blue-200 bg-blue-50/50 p-2.5">
                    <Button
                      size="sm"
                      variant="accent"
                      className="flex-1"
                      onClick={() => handleProposalAction(selectedNode.id, true)}
                    >
                      <Check className="h-3.5 w-3.5" />
                      Accept
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      className="flex-1"
                      onClick={() => handleProposalAction(selectedNode.id, false)}
                    >
                      <X className="h-3.5 w-3.5" />
                      Reject
                    </Button>
                  </div>
                )}

                <div>
                  <div className="text-[10px] font-semibold uppercase tracking-widest text-[#737373] mb-2">
                    Evidence Explorer ({evidence.length})
                  </div>
                  {loadingEvidence ? (
                    <p className="text-xs text-[#737373]">Loading source passages...</p>
                  ) : evidence.length === 0 ? (
                    <p className="text-xs text-[#737373]">
                      No passage citations linked to this node yet.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {evidence.map((ev) => (
                        <div
                          key={ev.id}
                          className="rounded-md border border-[#e5e5e5] bg-[#fafafa] p-2.5 space-y-1"
                        >
                          <div className="flex items-center justify-between text-[10px] text-[#737373]">
                            <span className="font-medium text-[#171717] truncate">
                              {ev.document_title || "Conversation"}
                              {ev.page_number ? ` · p. ${ev.page_number}` : ""}
                            </span>
                            <span className="uppercase">{ev.evidence_type}</span>
                          </div>
                          <p className="text-xs leading-relaxed text-[#404040]">
                            &ldquo;{ev.excerpt}&rdquo;
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="pt-2 border-t border-[#e5e5e5]">
                  <Button
                    size="sm"
                    variant="danger"
                    className="w-full"
                    onClick={async () => {
                      await api.deleteNode(selectedNode.id);
                      setSelectedNode(null);
                      await onRefresh();
                    }}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete node
                  </Button>
                </div>
              </div>
            )}

            {selectedEdge && (
              <div className="mt-3 space-y-4">
                <div className="flex items-center gap-2">
                  <Badge variant={selectedEdge.status === "proposed" ? "accent" : "default"}>
                    {selectedEdge.status}
                  </Badge>
                  <span className="text-[11px] text-[#737373]">
                    Confidence {(selectedEdge.confidence * 100).toFixed(0)}%
                  </span>
                </div>

                <p className="text-xs leading-relaxed text-[#404040]">
                  {selectedEdge.explanation || "Semantic relationship linking two concepts."}
                </p>

                {selectedEdge.status === "proposed" && (
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="accent"
                      className="flex-1"
                      onClick={() => handleProposalAction(selectedEdge.id, true)}
                    >
                      <Check className="h-3.5 w-3.5" />
                      Confirm link
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      className="flex-1"
                      onClick={() => handleProposalAction(selectedEdge.id, false)}
                    >
                      Reject
                    </Button>
                  </div>
                )}

                <Button
                  size="sm"
                  variant="danger"
                  className="w-full"
                  onClick={async () => {
                    await api.deleteEdge(selectedEdge.id);
                    setSelectedEdge(null);
                    await onRefresh();
                  }}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete edge
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
