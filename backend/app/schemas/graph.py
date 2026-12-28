from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

NodeType = Literal["document", "concept", "discovery", "personal_learning", "question"]
NodeStatus = Literal["accepted", "proposed", "rejected"]
NodeOrigin = Literal["source", "ai_inferred", "user_authored"]

RelationshipType = Literal[
    "EXTRACTED_FROM",
    "RELATED_TO",
    "SUPPORTS",
    "CONTRADICTS",
    "EXTENDS",
    "SYNTHESIZES",
    "INSPIRED_BY",
    "RAISES_QUESTION",
    "MENTIONED_IN",
    "DERIVED_FROM",
]


class NodeEvidenceCreate(BaseModel):
    chunk_id: Optional[str] = None
    message_id: Optional[str] = None
    evidence_type: Literal["supporting", "contradicting", "origin", "synthesis"] = "supporting"
    excerpt: str = Field(min_length=1, max_length=4000)
    document_title: Optional[str] = None
    page_number: Optional[int] = None


class NodeEvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    node_id: str
    chunk_id: Optional[str] = None
    message_id: Optional[str] = None
    evidence_type: str
    excerpt: str
    document_title: Optional[str] = None
    page_number: Optional[int] = None
    created_at: datetime


class GraphNodeCreate(BaseModel):
    conversation_id: Optional[str] = None
    document_id: Optional[str] = None
    node_type: NodeType = "concept"
    label: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=4000)
    status: NodeStatus = "accepted"
    origin: NodeOrigin = "user_authored"
    confidence: float = Field(default=0.95, ge=0.0, le=1.0)
    position_x: Optional[float] = None
    position_y: Optional[float] = None
    connect_to_node_id: Optional[str] = None
    relationship_type: Optional[RelationshipType] = None
    relationship_explanation: Optional[str] = None
    evidence: Optional[NodeEvidenceCreate] = None


class GraphNodeUpdate(BaseModel):
    label: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=4000)
    node_type: Optional[NodeType] = None
    status: Optional[NodeStatus] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    position_x: Optional[float] = None
    position_y: Optional[float] = None


class GraphNodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    conversation_id: Optional[str] = None
    document_id: Optional[str] = None
    node_type: str
    label: str
    description: str
    status: str
    origin: str
    confidence: float
    position_x: Optional[float] = None
    position_y: Optional[float] = None
    degree: int = 0
    evidence_count: int = 0
    created_at: datetime
    updated_at: datetime


class GraphEdgeCreate(BaseModel):
    conversation_id: Optional[str] = None
    source_node_id: str
    target_node_id: str
    relationship_type: RelationshipType = "RELATED_TO"
    explanation: str = Field(default="", max_length=2000)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    status: NodeStatus = "accepted"


class GraphEdgeUpdate(BaseModel):
    relationship_type: Optional[RelationshipType] = None
    explanation: Optional[str] = Field(default=None, max_length=2000)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    status: Optional[NodeStatus] = None


class GraphEdgeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    conversation_id: Optional[str] = None
    source_node_id: str
    target_node_id: str
    relationship_type: str
    explanation: str
    confidence: float
    status: str
    created_at: datetime


class GraphPayload(BaseModel):
    nodes: List[GraphNodeRead]
    edges: List[GraphEdgeRead]
    pending_proposals_count: int = 0


class ExtractedNodeCandidate(BaseModel):
    label: str = Field(min_length=1, max_length=255)
    type: NodeType = "concept"
    description: str = Field(default="", max_length=1000)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


class ExtractedEdgeCandidate(BaseModel):
    source: str = Field(min_length=1, max_length=255)
    target: str = Field(min_length=1, max_length=255)
    type: RelationshipType = "RELATED_TO"
    explanation: str = Field(default="", max_length=1000)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class GraphExtractionOutput(BaseModel):
    new_nodes: List[ExtractedNodeCandidate] = Field(default_factory=list)
    new_edges: List[ExtractedEdgeCandidate] = Field(default_factory=list)


class TimelineEvent(BaseModel):
    id: str
    kind: Literal["document", "node", "edge", "memory"]
    title: str
    subtitle: str
    status: str
    timestamp: datetime


class ActivityDay(BaseModel):
    date: str
    count: int
