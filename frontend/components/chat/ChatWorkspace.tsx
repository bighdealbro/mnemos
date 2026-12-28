"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  BookmarkPlus,
  Check,
  FileText,
  HelpCircle,
  Network,
  Paperclip,
  Send,
  Sparkles,
  X,
} from "lucide-react";

import { api } from "@/lib/api";
import type {
  Citation,
  Conversation,
  DocumentItem,
  GraphPayload,
  GraphProposal,
  Message,
  NodeType,
} from "@/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/primitives";
import { KnowledgeGraph } from "@/components/graph/KnowledgeGraph";

interface Props {
  conversationId: string;
}

export function ChatWorkspace({ conversationId }: Props) {
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [graph, setGraph] = useState<GraphPayload>({
    nodes: [],
    edges: [],
    pending_proposals_count: 0,
  });

  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [streamText, setStreamText] = useState("");
  const [streamCitations, setStreamCitations] = useState<Citation[]>([]);
  const [liveProposals, setLiveProposals] = useState<GraphProposal[]>([]);
  const [rightTab, setRightTab] = useState<"graph" | "sources">("graph");
  const [mobileTab, setMobileTab] = useState<"chat" | "sources" | "graph">("chat");
  const [useReranking, setUseReranking] = useState(false);
  const [savingFeedback, setSavingFeedback] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");

  const messagesEndRef = useRef<HTMLDivElement>(null);

  const loadAll = useCallback(async () => {
    const [conv, msgs, docs, g] = await Promise.all([
      api.getConversation(conversationId),
      api.listMessages(conversationId),
      api.listDocuments(),
      api.getConversationGraph(conversationId),
    ]);
    setConversation(conv);
    setTitleDraft(conv.title);
    setMessages(msgs);
    setDocuments(docs);
    setGraph(g);
  }, [conversationId]);

  useEffect(() => {
    loadAll().catch(() => {});
  }, [loadAll]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamText]);

  const handleRename = async () => {
    if (!conversation || !titleDraft.trim()) {
      setEditingTitle(false);
      return;
    }
    const updated = await api.updateConversation(conversation.id, {
      title: titleDraft.trim(),
    });
    setConversation(updated);
    setEditingTitle(false);
  };

  const handleAttachDoc = async (docId: string) => {
    await api.attachDocument(conversationId, docId);
    await loadAll();
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const prompt = input.trim();
    if (!prompt || streaming) return;

    setInput("");
    setStreaming(true);
    setStreamText("");
    setStreamCitations([]);
    setLiveProposals([]);

    const optimisticUser: Message = {
      id: `temp-${Date.now()}`,
      conversation_id: conversationId,
      role: "user",
      content: prompt,
      citations: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      await api.streamChat(
        conversationId,
        {
          message: prompt,
          use_contextual: true,
          use_reranking: useReranking,
        },
        {
          onCitations: (cites) => setStreamCitations(cites),
          onToken: (text) => setStreamText((prev) => prev + text),
          onProposals: (props) => setLiveProposals(props),
          onDone: async () => {
            await loadAll();
            setStreamText("");
            setStreamCitations([]);
          },
        }
      );
    } catch (err) {
      setStreamText(
        err instanceof Error ? `Error: ${err.message}` : "Failed to stream response."
      );
    } finally {
      setStreaming(false);
    }
  };

  // Trigger 3: Manual consolidation from an assistant message
  const handleConsolidate = async (
    msg: Message,
    nodeType: NodeType,
    labelPrefix: string
  ) => {
    const firstSentence =
      msg.content.split(/(?<=[.!?])\s+/)[0]?.slice(0, 72) || "Saved discovery";
    await api.createNode({
      conversation_id: conversationId,
      node_type: nodeType,
      label: `${labelPrefix}: ${firstSentence.replace(/\[Source:[^\]]+\]/g, "").trim()}`,
      description: msg.content.slice(0, 600),
      origin: "user_authored",
      evidence: {
        excerpt: msg.content.slice(0, 380),
        evidence_type: "supporting",
        document_title: msg.citations[0]?.document_title || conversation?.title,
        page_number: msg.citations[0]?.page_number || undefined,
      },
    });
    if (nodeType === "personal_learning") {
      await api.createMemory({
        conversation_id: conversationId,
        memory_type: "insight",
        content: msg.content.slice(0, 420),
      });
    }
    setSavingFeedback(`Saved as ${nodeType.replace("_", " ")}`);
    setTimeout(() => setSavingFeedback(null), 2500);
    const updatedGraph = await api.getConversationGraph(conversationId);
    setGraph(updatedGraph);
  };

  const handleProposalDecision = async (proposalId: string, accept: boolean) => {
    if (accept) await api.acceptProposal(proposalId);
    else await api.rejectProposal(proposalId);
    setLiveProposals((prev) => prev.filter((p) => p.id !== proposalId));
    const updatedGraph = await api.getConversationGraph(conversationId);
    setGraph(updatedGraph);
  };

  const attachedIds = new Set(conversation?.document_ids || []);
  const attachedDocs = documents.filter((d) => attachedIds.has(d.id));
  const unattachedDocs = documents.filter((d) => !attachedIds.has(d.id));

  return (
    <div className="flex h-full flex-col bg-white">
      {/* Header */}
      <div className="flex items-center justify-between gap-3 border-b border-[#e5e5e5] px-5 py-3">
        <div className="min-w-0 flex-1">
          {editingTitle ? (
            <div className="flex items-center gap-2">
              <input
                value={titleDraft}
                onChange={(e) => setTitleDraft(e.target.value)}
                onBlur={handleRename}
                onKeyDown={(e) => e.key === "Enter" && handleRename()}
                autoFocus
                className="h-8 w-full max-w-md rounded border border-[#171717] px-2 text-sm font-medium focus:outline-none"
              />
            </div>
          ) : (
            <button
              onClick={() => setEditingTitle(true)}
              className="text-left text-base font-semibold tracking-tight text-[#171717] hover:underline truncate max-w-full"
              title="Click to rename conversation"
            >
              {conversation?.title || "Loading..."}
            </button>
          )}
          {conversation?.summary && (
            <p className="mt-0.5 truncate text-xs text-[#737373]">
              {conversation.summary}
            </p>
          )}
        </div>

        <div className="hidden lg:flex items-center gap-2">
          <label className="flex items-center gap-1.5 text-xs text-[#737373] cursor-pointer">
            <input
              type="checkbox"
              checked={useReranking}
              onChange={(e) => setUseReranking(e.target.checked)}
              className="accent-[#171717]"
            />
            Rerank passages
          </label>
          <div className="inline-flex rounded-md border border-[#e5e5e5] bg-[#f5f5f5] p-0.5">
            <button
              onClick={() => setRightTab("graph")}
              className={`px-2.5 py-1 text-xs rounded ${
                rightTab === "graph"
                  ? "bg-white text-[#171717] font-medium"
                  : "text-[#737373]"
              }`}
            >
              <Network className="inline h-3.5 w-3.5 mr-1" />
              Graph ({graph.nodes.length})
            </button>
            <button
              onClick={() => setRightTab("sources")}
              className={`px-2.5 py-1 text-xs rounded ${
                rightTab === "sources"
                  ? "bg-white text-[#171717] font-medium"
                  : "text-[#737373]"
              }`}
            >
              <FileText className="inline h-3.5 w-3.5 mr-1" />
              Sources ({attachedDocs.length})
            </button>
          </div>
        </div>
      </div>

      {/* Mobile switchable tabs */}
      <div className="flex border-b border-[#e5e5e5] lg:hidden">
        {(["chat", "sources", "graph"] as const).map((tab) => (
          <button
            key={tab}
            onClick={() => setMobileTab(tab)}
            className={`flex-1 py-2 text-xs font-medium capitalize border-b-2 ${
              mobileTab === tab
                ? "border-[#171717] text-[#171717]"
                : "border-transparent text-[#737373]"
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {/* Split Workspace */}
      <div className="flex flex-1 min-h-0 overflow-hidden">
        {/* Left: Conversation */}
        <section
          className={`${
            mobileTab === "chat" ? "flex" : "hidden lg:flex"
          } flex-1 flex-col min-w-0 border-r border-[#e5e5e5]`}
        >
          {savingFeedback && (
            <div className="border-b border-[#e5e5e5] bg-[#fafafa] px-4 py-1.5 text-xs text-[#2563eb] font-medium">
              {savingFeedback}
            </div>
          )}

          <div className="flex-1 overflow-y-auto px-5 py-6 space-y-6">
            {messages.length === 0 && !streaming && (
              <div className="mx-auto max-w-lg py-16 text-center space-y-2">
                <h2 className="text-base font-medium text-[#171717]">
                  Explore your personal knowledge network
                </h2>
                <p className="text-xs leading-relaxed text-[#737373]">
                  Ask questions grounded in your uploaded documents. Mnemos cites source pages,
                  remembers prior insights, and proposes cross-document connections on the graph.
                </p>
              </div>
            )}

            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`max-w-2xl ${msg.role === "user" ? "ml-auto" : "mr-auto"}`}
              >
                <div
                  className={`rounded-lg px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                    msg.role === "user"
                      ? "bg-[#f5f5f5] text-[#171717] border border-[#e5e5e5]"
                      : "bg-white text-[#171717] border border-[#e5e5e5]"
                  }`}
                >
                  {msg.content}
                </div>

                {msg.role === "assistant" && (
                  <div className="mt-2 space-y-2">
                    {msg.citations && msg.citations.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-[#737373]">
                        <span className="font-medium text-[#525252]">Sources:</span>
                        {msg.citations.slice(0, 4).map((c) => (
                          <Badge key={c.chunk_id} variant="muted">
                            {c.document_title}
                            {c.page_number ? ` · p. ${c.page_number}` : ""}
                          </Badge>
                        ))}
                      </div>
                    )}

                    {/* Manual Consolidation Actions (Trigger 3) */}
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        onClick={() =>
                          handleConsolidate(msg, "personal_learning", "Insight")
                        }
                        className="inline-flex items-center gap-1 rounded border border-[#e5e5e5] bg-white px-2 py-1 text-[11px] text-[#525252] hover:bg-[#f5f5f5] hover:text-[#171717]"
                      >
                        <BookmarkPlus className="h-3 w-3" />
                        Save as insight
                      </button>
                      <button
                        onClick={() => handleConsolidate(msg, "concept", "Concept")}
                        className="inline-flex items-center gap-1 rounded border border-[#e5e5e5] bg-white px-2 py-1 text-[11px] text-[#525252] hover:bg-[#f5f5f5] hover:text-[#171717]"
                      >
                        <Sparkles className="h-3 w-3" />
                        Create concept
                      </button>
                      <button
                        onClick={() => handleConsolidate(msg, "question", "Question")}
                        className="inline-flex items-center gap-1 rounded border border-[#e5e5e5] bg-white px-2 py-1 text-[11px] text-[#525252] hover:bg-[#f5f5f5] hover:text-[#171717]"
                      >
                        <HelpCircle className="h-3 w-3" />
                        Save open question
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}

            {/* Streaming Assistant Bubble */}
            {streaming && (
              <div className="max-w-2xl mr-auto space-y-2">
                <div className="rounded-lg border border-[#e5e5e5] bg-white px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap text-[#171717]">
                  {streamText || "Retrieving passages and synthesizing..."}
                </div>
                {streamCitations.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-[#737373]">
                    <span>Grounded in:</span>
                    {streamCitations.slice(0, 4).map((c) => (
                      <Badge key={c.chunk_id} variant="muted">
                        {c.document_title}
                      </Badge>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Proposed Graph Updates Banner */}
            {liveProposals.length > 0 && (
              <div className="max-w-2xl rounded-lg border border-blue-200 bg-blue-50/40 p-3.5 space-y-2.5">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#2563eb]">
                  <Sparkles className="h-3.5 w-3.5" />
                  Proposed knowledge graph updates
                </div>
                {liveProposals.map((p) => (
                  <div
                    key={p.id}
                    className="flex items-start justify-between gap-3 rounded-md border border-[#e5e5e5] bg-white p-2.5"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-medium text-[#171717]">{p.label}</div>
                      <p className="text-[11px] text-[#737373] mt-0.5">{p.description}</p>
                    </div>
                    <div className="flex shrink-0 gap-1">
                      <Button
                        size="sm"
                        variant="accent"
                        onClick={() => handleProposalDecision(p.id, true)}
                      >
                        <Check className="h-3 w-3" />
                        Accept
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => handleProposalDecision(p.id, false)}
                      >
                        <X className="h-3 w-3" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input Composer */}
          <form
            onSubmit={handleSend}
            className="border-t border-[#e5e5e5] bg-white p-4"
          >
            <div className="mx-auto flex max-w-2xl items-center gap-2">
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask a question about your knowledge..."
                disabled={streaming}
                className="h-10 flex-1 rounded-md border border-[#e5e5e5] bg-[#fafafa] px-3.5 text-sm text-[#171717] placeholder:text-[#737373] focus:border-[#171717] focus:bg-white focus:outline-none"
              />
              <Button type="submit" disabled={streaming || !input.trim()} size="lg">
                <Send className="h-4 w-4" />
              </Button>
            </div>
          </form>
        </section>

        {/* Right: Contextual Graph or Sources */}
        <section
          className={`${
            mobileTab !== "chat" ? "flex" : "hidden lg:flex"
          } w-full lg:w-[48%] flex-col min-w-0 bg-[#fafafa]`}
        >
          {(mobileTab === "graph" || (mobileTab === "chat" && rightTab === "graph")) && (
            <KnowledgeGraph
              graph={graph}
              conversationId={conversationId}
              onRefresh={loadAll}
              compact
            />
          )}

          {(mobileTab === "sources" || (mobileTab === "chat" && rightTab === "sources")) && (
            <div className="flex-1 overflow-y-auto p-4 space-y-5 bg-white">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-widest text-[#737373] mb-2">
                  Attached to this conversation ({attachedDocs.length})
                </h3>
                {attachedDocs.length === 0 ? (
                  <p className="text-xs text-[#737373]">
                    No specific documents attached. Queries search across your entire library by default.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {attachedDocs.map((doc) => (
                      <div
                        key={doc.id}
                        className="rounded-md border border-[#e5e5e5] bg-[#fafafa] p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-medium text-[#171717] truncate">
                            {doc.title}
                          </span>
                          <Badge>{doc.source_type.toUpperCase()}</Badge>
                        </div>
                        <div className="mt-1 text-[11px] text-[#737373]">
                          {doc.chunk_count} chunks · {doc.processing_status}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {unattachedDocs.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-widest text-[#737373] mb-2">
                    Attach from library
                  </h3>
                  <div className="space-y-1.5">
                    {unattachedDocs.map((doc) => (
                      <div
                        key={doc.id}
                        className="flex items-center justify-between gap-2 rounded-md border border-[#e5e5e5] p-2.5"
                      >
                        <div className="min-w-0">
                          <div className="truncate text-xs font-medium text-[#171717]">
                            {doc.title}
                          </div>
                          <div className="text-[11px] text-[#737373]">
                            {doc.chunk_count} chunks
                          </div>
                        </div>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => handleAttachDoc(doc.id)}
                        >
                          <Paperclip className="h-3 w-3" />
                          Attach
                        </Button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
