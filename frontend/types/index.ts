export interface Profile {
  id: string;
  email: string;
  display_name: string;
  preferences: {
    explanation_style?: string;
    cite_pages?: boolean;
    [key: string]: unknown;
  };
  created_at: string;
}

export interface Conversation {
  id: string;
  user_id: string;
  title: string;
  summary: string;
  document_ids: string[];
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_number?: number | null;
  section?: string | null;
  excerpt: string;
  score: number;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  citations: Citation[];
  created_at: string;
}

export interface DocumentItem {
  id: string;
  user_id: string;
  title: string;
  author?: string | null;
  source_type: "pdf" | "txt" | "md" | "url";
  source_url?: string | null;
  filename?: string | null;
  topics: string[];
  processing_status: "pending" | "processing" | "completed" | "failed";
  error_message?: string | null;
  chunk_count: number;
  checksum: string;
  created_at: string;
  updated_at: string;
}

export type NodeType =
  | "document"
  | "concept"
  | "discovery"
  | "personal_learning"
  | "question";

export type RelationshipType =
  | "EXTRACTED_FROM"
  | "RELATED_TO"
  | "SUPPORTS"
  | "CONTRADICTS"
  | "EXTENDS"
  | "SYNTHESIZES"
  | "INSPIRED_BY"
  | "RAISES_QUESTION"
  | "MENTIONED_IN"
  | "DERIVED_FROM";

export interface GraphNodeItem {
  id: string;
  user_id: string;
  conversation_id?: string | null;
  document_id?: string | null;
  node_type: NodeType;
  label: string;
  description: string;
  status: "accepted" | "proposed" | "rejected";
  origin: "source" | "ai_inferred" | "user_authored";
  confidence: number;
  position_x?: number | null;
  position_y?: number | null;
  degree: number;
  evidence_count: number;
  created_at: string;
  updated_at: string;
}

export interface GraphEdgeItem {
  id: string;
  user_id: string;
  conversation_id?: string | null;
  source_node_id: string;
  target_node_id: string;
  relationship_type: RelationshipType;
  explanation: string;
  confidence: number;
  status: "accepted" | "proposed" | "rejected";
  created_at: string;
}

export interface GraphPayload {
  nodes: GraphNodeItem[];
  edges: GraphEdgeItem[];
  pending_proposals_count: number;
}

export interface NodeEvidenceItem {
  id: string;
  node_id: string;
  chunk_id?: string | null;
  message_id?: string | null;
  evidence_type: "supporting" | "contradicting" | "origin" | "synthesis";
  excerpt: string;
  document_title?: string | null;
  page_number?: number | null;
  created_at: string;
}

export interface GraphProposal {
  id: string;
  kind: "node" | "edge";
  node_type?: string;
  relationship_type?: string;
  label: string;
  description: string;
  status: string;
}

export interface MemoryItem {
  id: string;
  user_id: string;
  conversation_id?: string | null;
  memory_type: "conversation" | "preference" | "insight" | "question" | "interest";
  content: string;
  created_at: string;
  updated_at: string;
}

export interface TimelineEvent {
  id: string;
  kind: "document" | "node" | "edge" | "memory";
  title: string;
  subtitle: string;
  status: string;
  timestamp: string;
}

export interface ActivityDay {
  date: string;
  count: number;
}
