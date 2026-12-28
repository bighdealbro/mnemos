import type {
  ActivityDay,
  Citation,
  Conversation,
  DocumentItem,
  GraphEdgeItem,
  GraphNodeItem,
  GraphPayload,
  GraphProposal,
  MemoryItem,
  Message,
  NodeEvidenceItem,
  NodeType,
  Profile,
  RelationshipType,
  TimelineEvent,
} from "@/types";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

const TOKEN_STORAGE_KEY = "mnemos_access_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  tokenOverride?: string | null
): Promise<T> {
  const token = tokenOverride !== undefined ? tokenOverride : getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  // Auth & Profile
  createDevSession: (email: string, displayName: string) =>
    apiFetch<{ access_token: string; profile: Profile }>(
      "/api/v1/auth/dev-session",
      {
        method: "POST",
        body: JSON.stringify({ email, display_name: displayName }),
      },
      null
    ),

  getProfile: (tokenOverride?: string | null) =>
    apiFetch<Profile>("/api/v1/profile", {}, tokenOverride),

  updateProfile: (payload: {
    display_name?: string;
    preferences?: Record<string, unknown>;
  }) =>
    apiFetch<Profile>("/api/v1/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Conversations
  listConversations: (query?: string) =>
    apiFetch<Conversation[]>(
      `/api/v1/conversations${query ? `?q=${encodeURIComponent(query)}` : ""}`
    ),

  createConversation: (title: string, documentIds: string[] = []) =>
    apiFetch<Conversation>("/api/v1/conversations", {
      method: "POST",
      body: JSON.stringify({ title, document_ids: documentIds }),
    }),

  getConversation: (id: string) =>
    apiFetch<Conversation>(`/api/v1/conversations/${id}`),

  updateConversation: (id: string, payload: { title?: string; summary?: string }) =>
    apiFetch<Conversation>(`/api/v1/conversations/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteConversation: (id: string) =>
    apiFetch<void>(`/api/v1/conversations/${id}`, { method: "DELETE" }),

  listMessages: (id: string) =>
    apiFetch<Message[]>(`/api/v1/conversations/${id}/messages`),

  attachDocument: (conversationId: string, documentId: string) =>
    apiFetch<{ attached: boolean }>(
      `/api/v1/conversations/${conversationId}/documents/${documentId}`,
      { method: "POST" }
    ),

  // Documents
  listDocuments: () => apiFetch<DocumentItem[]>("/api/v1/documents"),

  uploadDocument: (formData: FormData) =>
    apiFetch<DocumentItem>("/api/v1/documents", {
      method: "POST",
      body: formData,
    }),

  ingestUrl: (payload: {
    url: string;
    title?: string;
    author?: string;
    conversation_id?: string;
  }) =>
    apiFetch<DocumentItem>("/api/v1/documents/url", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getDocumentStatus: (id: string) =>
    apiFetch<{
      id: string;
      processing_status: string;
      chunk_count: number;
      error_message?: string | null;
    }>(`/api/v1/documents/${id}/status`),

  deleteDocument: (id: string) =>
    apiFetch<void>(`/api/v1/documents/${id}`, { method: "DELETE" }),

  // Knowledge Graph
  getConversationGraph: (conversationId: string) =>
    apiFetch<GraphPayload>(`/api/v1/conversations/${conversationId}/graph`),

  getGlobalGraph: () => apiFetch<GraphPayload>("/api/v1/graph/global"),

  getTimeline: () => apiFetch<TimelineEvent[]>("/api/v1/graph/timeline"),

  getActivityHeatmap: () => apiFetch<ActivityDay[]>("/api/v1/graph/activity"),

  getNodeEvidence: (nodeId: string) =>
    apiFetch<NodeEvidenceItem[]>(`/api/v1/graph/nodes/${nodeId}/evidence`),

  createNode: (payload: {
    conversation_id?: string;
    document_id?: string;
    node_type: NodeType;
    label: string;
    description: string;
    origin?: "source" | "ai_inferred" | "user_authored";
    connect_to_node_id?: string;
    relationship_type?: RelationshipType;
    relationship_explanation?: string;
    evidence?: {
      excerpt: string;
      evidence_type?: "supporting" | "contradicting" | "origin" | "synthesis";
      document_title?: string;
      page_number?: number;
    };
  }) =>
    apiFetch<GraphNodeItem>("/api/v1/graph/nodes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateNode: (
    id: string,
    payload: {
      label?: string;
      description?: string;
      node_type?: NodeType;
      position_x?: number;
      position_y?: number;
    }
  ) =>
    apiFetch<GraphNodeItem>(`/api/v1/graph/nodes/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteNode: (id: string) =>
    apiFetch<void>(`/api/v1/graph/nodes/${id}`, { method: "DELETE" }),

  createEdge: (payload: {
    conversation_id?: string;
    source_node_id: string;
    target_node_id: string;
    relationship_type: RelationshipType;
    explanation: string;
  }) =>
    apiFetch<GraphEdgeItem>("/api/v1/graph/edges", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteEdge: (id: string) =>
    apiFetch<void>(`/api/v1/graph/edges/${id}`, { method: "DELETE" }),

  acceptProposal: (proposalId: string) =>
    apiFetch<{ id: string; status: string }>(
      `/api/v1/graph/proposals/${proposalId}/accept`,
      { method: "POST" }
    ),

  rejectProposal: (proposalId: string) =>
    apiFetch<{ id: string; status: string }>(
      `/api/v1/graph/proposals/${proposalId}/reject`,
      { method: "POST" }
    ),

  // Memories
  listMemories: (memoryType?: string) =>
    apiFetch<MemoryItem[]>(
      `/api/v1/memories${memoryType ? `?memory_type=${encodeURIComponent(memoryType)}` : ""}`
    ),

  createMemory: (payload: {
    memory_type: MemoryItem["memory_type"];
    content: string;
    conversation_id?: string;
  }) =>
    apiFetch<MemoryItem>("/api/v1/memories", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteMemory: (id: string) =>
    apiFetch<void>(`/api/v1/memories/${id}`, { method: "DELETE" }),

  // Streaming Chat (SSE)
  async streamChat(
    conversationId: string,
    payload: {
      message: string;
      document_ids?: string[];
      use_contextual?: boolean;
      use_reranking?: boolean;
    },
    handlers: {
      onCitations?: (citations: Citation[], latencyMs: number) => void;
      onToken?: (text: string) => void;
      onProposals?: (proposals: GraphProposal[]) => void;
      onDone?: (messageId: string) => void;
    }
  ): Promise<void> {
    const token = getStoredToken();
    const res = await fetch(
      `${API_BASE_URL}/api/v1/conversations/${conversationId}/chat`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ ...payload, stream: true }),
      }
    );

    if (!res.ok || !res.body) {
      throw new Error(`Chat request failed (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";

      for (const block of parts) {
        let eventName = "message";
        let dataLine = "";
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLine += line.slice(5).trim();
          }
        }
        if (!dataLine) continue;
        try {
          const parsed = JSON.parse(dataLine);
          if (eventName === "citations") {
            handlers.onCitations?.(parsed.citations || [], parsed.latency_ms || 0);
          } else if (eventName === "token") {
            handlers.onToken?.(parsed.text || "");
          } else if (eventName === "proposals") {
            handlers.onProposals?.(parsed.proposals || []);
          } else if (eventName === "done") {
            handlers.onDone?.(parsed.message_id || "");
          }
        } catch {
          // ignore malformed SSE chunk
        }
      }
    }
  },
};
