from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.entities import (
    Document,
    DocumentChunk,
    GraphEdge,
    GraphNode,
    Memory,
    NodeEvidence,
)
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.graph_repository import GraphRepository
from app.schemas.chat import RetrievedPassage
from app.schemas.graph import (
    ActivityDay,
    GraphEdgeCreate,
    GraphEdgeRead,
    GraphEdgeUpdate,
    GraphNodeCreate,
    GraphNodeRead,
    GraphNodeUpdate,
    GraphPayload,
    NodeEvidenceRead,
    TimelineEvent,
)
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService
from app.utils.vectors import cosine_similarity

VALID_RELATIONSHIPS = {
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
}


class GraphService:
    """
    Dynamic Knowledge Graph service:
    - Trigger 1: Document upload -> document node + extracted concepts + EXTRACTED_FROM/MENTIONED_IN
    - Trigger 2: Conversation milestone -> background extraction of discoveries/questions/edges
    - Trigger 3: Manual consolidation -> save insight, concept, question, or custom edge
    - Trigger 4: Cross-document discovery -> propose synthesis/contradiction nodes & edges
    - Consolidation algorithm: semantic deduplication + strict evidence attachment
    """

    def __init__(
        self,
        db: Session,
        settings: Settings | None = None,
        embedding_service: EmbeddingService | None = None,
        llm_service: LLMService | None = None,
    ):
        self.db = db
        self.settings = settings or get_settings()
        self.repo = GraphRepository(db)
        self.conv_repo = ConversationRepository(db)
        self.embedding_service = embedding_service or EmbeddingService(self.settings)
        self.llm_service = llm_service or LLMService(self.settings)

    def get_conversation_graph(self, user_id: str, conversation_id: str) -> GraphPayload:
        conv = self.conv_repo.get_for_user(conversation_id, user_id)
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found."
            )
        doc_ids = self.conv_repo.get_attached_document_ids(conversation_id)
        nodes, edges = self.repo.get_graph_for_conversation(
            user_id=user_id, conversation_id=conversation_id, document_ids=doc_ids
        )
        return self._serialize_graph(nodes, edges)

    def get_global_graph(self, user_id: str) -> GraphPayload:
        nodes = self.repo.list_nodes(user_id=user_id)
        edges = self.repo.list_edges(user_id=user_id)
        return self._serialize_graph(nodes, edges)

    def find_relevant_nodes(self, user_id: str, query: str, top_k: int = 6) -> List[GraphNode]:
        nodes = self.repo.list_nodes(user_id=user_id)
        if not nodes:
            return []
        q_vec = self.embedding_service.embed_text(query)
        scored = []
        for node in nodes:
            if node.status != "accepted":
                continue
            emb = node.embedding or self.embedding_service.embed_text(
                f"{node.label}: {node.description}"
            )
            sim = cosine_similarity(q_vec, emb)
            if sim >= 0.12:
                scored.append((sim, node))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [n for _, n in scored[:top_k]]

    def create_node_manual(self, user_id: str, payload: GraphNodeCreate) -> GraphNodeRead:
        emb = self.embedding_service.embed_text(f"{payload.label}: {payload.description}")
        node = GraphNode(
            user_id=user_id,
            conversation_id=payload.conversation_id,
            document_id=payload.document_id,
            node_type=payload.node_type,
            label=payload.label.strip(),
            description=payload.description.strip(),
            status=payload.status,
            origin=payload.origin,
            confidence=payload.confidence,
            position_x=payload.position_x,
            position_y=payload.position_y,
            embedding=emb,
        )
        node = self.repo.create_node(node)

        if payload.evidence is not None:
            self.repo.add_evidence(
                NodeEvidence(
                    node_id=node.id,
                    chunk_id=payload.evidence.chunk_id,
                    message_id=payload.evidence.message_id,
                    evidence_type=payload.evidence.evidence_type,
                    excerpt=payload.evidence.excerpt,
                    document_title=payload.evidence.document_title,
                    page_number=payload.evidence.page_number,
                )
            )

        if payload.connect_to_node_id:
            target = self.repo.get_node(payload.connect_to_node_id, user_id)
            if target is not None:
                rel = payload.relationship_type or "INSPIRED_BY"
                self._upsert_edge(
                    user_id=user_id,
                    source_id=node.id,
                    target_id=target.id,
                    relationship_type=rel,
                    explanation=payload.relationship_explanation
                    or f"Connected manually by user ({rel}).",
                    confidence=0.95,
                    status_val="accepted",
                    conversation_id=payload.conversation_id,
                )

        return self._serialize_node(node, degree=1 if payload.connect_to_node_id else 0)

    def update_node(self, user_id: str, node_id: str, payload: GraphNodeUpdate) -> GraphNodeRead:
        node = self.repo.get_node(node_id, user_id)
        if node is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")
        if payload.label is not None:
            node.label = payload.label.strip()
        if payload.description is not None:
            node.description = payload.description.strip()
        if payload.node_type is not None:
            node.node_type = payload.node_type
        if payload.status is not None:
            node.status = payload.status
        if payload.confidence is not None:
            node.confidence = payload.confidence
        if payload.position_x is not None:
            node.position_x = payload.position_x
        if payload.position_y is not None:
            node.position_y = payload.position_y
        if payload.label is not None or payload.description is not None:
            node.embedding = self.embedding_service.embed_text(f"{node.label}: {node.description}")
        self.db.commit()
        self.db.refresh(node)
        return self._serialize_node(node)

    def delete_node(self, user_id: str, node_id: str) -> None:
        node = self.repo.get_node(node_id, user_id)
        if node is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")
        self.db.delete(node)
        self.db.commit()

    def create_edge_manual(self, user_id: str, payload: GraphEdgeCreate) -> GraphEdgeRead:
        if payload.source_node_id == payload.target_node_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot connect a node to itself.",
            )
        src = self.repo.get_node(payload.source_node_id, user_id)
        tgt = self.repo.get_node(payload.target_node_id, user_id)
        if src is None or tgt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Source or target node not found.",
            )
        edge = self._upsert_edge(
            user_id=user_id,
            source_id=src.id,
            target_id=tgt.id,
            relationship_type=payload.relationship_type,
            explanation=payload.explanation,
            confidence=payload.confidence,
            status_val=payload.status,
            conversation_id=payload.conversation_id,
        )
        return GraphEdgeRead.model_validate(edge)

    def update_edge(self, user_id: str, edge_id: str, payload: GraphEdgeUpdate) -> GraphEdgeRead:
        edge = self.repo.get_edge(edge_id, user_id)
        if edge is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edge not found.")
        if payload.relationship_type is not None:
            edge.relationship_type = payload.relationship_type
        if payload.explanation is not None:
            edge.explanation = payload.explanation
        if payload.confidence is not None:
            edge.confidence = payload.confidence
        if payload.status is not None:
            edge.status = payload.status
        self.db.commit()
        self.db.refresh(edge)
        return GraphEdgeRead.model_validate(edge)

    def delete_edge(self, user_id: str, edge_id: str) -> None:
        edge = self.repo.get_edge(edge_id, user_id)
        if edge is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edge not found.")
        self.db.delete(edge)
        self.db.commit()

    def decide_proposal(self, user_id: str, proposal_id: str, accept: bool) -> dict:
        new_status = "accepted" if accept else "rejected"
        node = self.repo.get_node(proposal_id, user_id)
        if node is not None:
            node.status = new_status
            # When accepting a proposed node, also accept edges directly attached to it
            if accept:
                edges = self.repo.list_edges(user_id=user_id)
                for edge in edges:
                    if edge.status == "proposed" and (
                        edge.source_node_id == node.id or edge.target_node_id == node.id
                    ):
                        edge.status = "accepted"
            self.db.commit()
            return {"kind": "node", "id": node.id, "status": node.status}

        edge = self.repo.get_edge(proposal_id, user_id)
        if edge is not None:
            edge.status = new_status
            self.db.commit()
            return {"kind": "edge", "id": edge.id, "status": edge.status}

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found.")

    def get_node_evidence(self, user_id: str, node_id: str) -> List[NodeEvidenceRead]:
        node = self.repo.get_node(node_id, user_id)
        if node is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")
        items = self.repo.list_evidence(node.id)
        return [NodeEvidenceRead.model_validate(item) for item in items]

    # ------------------------------------------------------------------
    # Trigger 1: Document upload -> automatic document & concept nodes
    # ------------------------------------------------------------------
    def ingest_document_concepts(self, doc: Document, chunks: List[DocumentChunk]) -> List[str]:
        existing_nodes = self.repo.list_nodes(user_id=doc.user_id)
        existing_edges = self.repo.list_edges(user_id=doc.user_id)

        # Create or reuse Document node
        doc_node = next(
            (n for n in existing_nodes if n.node_type == "document" and n.document_id == doc.id),
            None,
        )
        if doc_node is None:
            doc_node = self.repo.create_node(
                GraphNode(
                    user_id=doc.user_id,
                    document_id=doc.id,
                    node_type="document",
                    label=doc.title,
                    description=f"Source document ({doc.source_type.upper()}){f' by {doc.author}' if doc.author else ''}.",
                    status="accepted",
                    origin="source",
                    confidence=1.0,
                    embedding=self.embedding_service.embed_text(doc.title),
                )
            )
            existing_nodes.append(doc_node)

        sample_text = "\n\n".join(c.content for c in chunks[:8])
        node_by_id = {n.id: n for n in existing_nodes}
        extraction = self.llm_service.extract_graph_updates(
            source_text=sample_text,
            existing_nodes=[
                {"label": n.label, "node_type": n.node_type} for n in existing_nodes
            ],
            existing_edges=[
                {
                    "source_label": node_by_id[e.source_node_id].label,
                    "target_label": node_by_id[e.target_node_id].label,
                    "relationship_type": e.relationship_type,
                }
                for e in existing_edges
                if e.source_node_id in node_by_id and e.target_node_id in node_by_id
            ],
            mode="document",
            doc_title=doc.title,
        )

        label_to_node: Dict[str, GraphNode] = {n.label.lower(): n for n in existing_nodes}
        topics: List[str] = []

        for cand in extraction.new_nodes[:12]:
            matched, was_reused = self._consolidate_node(
                user_id=doc.user_id,
                label=cand.label,
                node_type="concept" if cand.type == "concept" else cand.type,
                description=cand.description,
                confidence=cand.confidence,
                status_val="accepted",
                origin="source",
                existing_nodes=existing_nodes,
                document_id=doc.id,
            )
            if not was_reused:
                existing_nodes.append(matched)
            label_to_node[matched.label.lower()] = matched
            label_to_node[cand.label.lower()] = matched
            topics.append(matched.label)

            # Attach supporting chunk excerpt as evidence
            best_chunk = self._find_best_chunk_for_label(cand.label, chunks)
            if best_chunk is not None:
                self.repo.add_evidence(
                    NodeEvidence(
                        node_id=matched.id,
                        chunk_id=best_chunk.id,
                        evidence_type="origin" if not was_reused else "supporting",
                        excerpt=best_chunk.content[:420],
                        document_title=doc.title,
                        page_number=best_chunk.page_number,
                    )
                )

            # Policy: existing concept in another doc -> MENTIONED_IN; new -> EXTRACTED_FROM
            rel_type = "MENTIONED_IN" if was_reused else "EXTRACTED_FROM"
            self._upsert_edge(
                user_id=doc.user_id,
                source_id=matched.id,
                target_id=doc_node.id,
                relationship_type=rel_type,
                explanation=(
                    f"Concept '{matched.label}' also appears in '{doc.title}'."
                    if was_reused
                    else f"Concept '{matched.label}' was extracted from '{doc.title}'."
                ),
                confidence=max(0.85, cand.confidence),
                status_val="accepted",
            )

        for edge_cand in extraction.new_edges[:15]:
            src = label_to_node.get(edge_cand.source.lower())
            tgt = label_to_node.get(edge_cand.target.lower())
            if src is None or tgt is None or src.id == tgt.id:
                continue
            rel = edge_cand.type if edge_cand.type in VALID_RELATIONSHIPS else "RELATED_TO"
            is_cross_doc = (
                src.document_id is not None
                and tgt.document_id is not None
                and src.document_id != tgt.document_id
            )
            edge_status = (
                "proposed"
                if (is_cross_doc or rel == "CONTRADICTS" or edge_cand.confidence < 0.85)
                else "accepted"
            )
            self._upsert_edge(
                user_id=doc.user_id,
                source_id=src.id,
                target_id=tgt.id,
                relationship_type=rel,
                explanation=edge_cand.explanation or f"{src.label} {rel.lower()} {tgt.label}.",
                confidence=edge_cand.confidence,
                status_val=edge_status,
            )

        return topics

    # ------------------------------------------------------------------
    # Trigger 2 & 4: Conversation milestone & Cross-document discovery
    # ------------------------------------------------------------------
    def propose_from_chat_turn(
        self,
        user_id: str,
        conversation_id: str,
        query: str,
        answer: str,
        passages: List[RetrievedPassage],
        message_id: Optional[str] = None,
    ) -> List[dict]:
        """
        Inspect retrieved passages and conversation exchange to propose durable
        cross-document syntheses or conversation discoveries without polluting the graph.
        """
        proposals: List[dict] = []
        existing_nodes = self.repo.list_nodes(user_id=user_id)
        doc_ids_in_passages = list({p.document_id for p in passages})

        # Trigger 4: Cross-document discovery when >= 2 distinct documents contribute evidence
        if len(doc_ids_in_passages) >= 2:
            doc_titles = list({p.document_title for p in passages})[:3]
            synthesis_label = f"Synthesis: {query.strip().rstrip('?')[:58]}"
            desc = (
                f"Cross-document synthesis connecting {', '.join(doc_titles)} in response to: "
                f"{query.strip()[:180]}"
            )
            node, was_reused = self._consolidate_node(
                user_id=user_id,
                label=synthesis_label,
                node_type="discovery",
                description=desc,
                confidence=0.82,
                status_val="proposed",
                origin="ai_inferred",
                existing_nodes=existing_nodes,
                conversation_id=conversation_id,
            )
            if not was_reused:
                existing_nodes.append(node)
                for p in passages[:3]:
                    self.repo.add_evidence(
                        NodeEvidence(
                            node_id=node.id,
                            chunk_id=p.chunk_id,
                            message_id=message_id,
                            evidence_type="synthesis",
                            excerpt=p.content[:360],
                            document_title=p.document_title,
                            page_number=p.page_number,
                        )
                    )
                # Connect synthesis node to each participating document's node
                for doc_id in doc_ids_in_passages[:3]:
                    doc_node = next(
                        (n for n in existing_nodes if n.document_id == doc_id and n.node_type == "document"),
                        None,
                    )
                    if doc_node is not None:
                        self._upsert_edge(
                            user_id=user_id,
                            source_id=node.id,
                            target_id=doc_node.id,
                            relationship_type="DERIVED_FROM",
                            explanation=f"Synthesized using passages from {doc_node.label}.",
                            confidence=0.84,
                            status_val="proposed",
                            conversation_id=conversation_id,
                        )
                proposals.append(
                    {
                        "id": node.id,
                        "kind": "node",
                        "node_type": node.node_type,
                        "label": node.label,
                        "description": node.description,
                        "status": node.status,
                    }
                )

        # Trigger 2: Check for contradiction signals or explicit open questions
        lower_ans = answer.lower()
        if any(w in lower_ans for w in ("contradict", "disagree", "tension between", "however, unlike")):
            concept_nodes = [
                n for n in existing_nodes if n.node_type == "concept" and n.document_id in doc_ids_in_passages
            ]
            if len(concept_nodes) >= 2:
                edge = self._upsert_edge(
                    user_id=user_id,
                    source_id=concept_nodes[0].id,
                    target_id=concept_nodes[1].id,
                    relationship_type="CONTRADICTS",
                    explanation="Potential tension identified across sources during conversation.",
                    confidence=0.76,
                    status_val="proposed",
                    conversation_id=conversation_id,
                )
                proposals.append(
                    {
                        "id": edge.id,
                        "kind": "edge",
                        "relationship_type": edge.relationship_type,
                        "label": f"{concept_nodes[0].label} -> {concept_nodes[1].label}",
                        "description": edge.explanation,
                        "status": edge.status,
                    }
                )

        return proposals

    # ------------------------------------------------------------------
    # Analytics: Knowledge Timeline & Discovery Heatmap
    # ------------------------------------------------------------------
    def get_timeline(self, user_id: str, limit: int = 40) -> List[TimelineEvent]:
        events: List[TimelineEvent] = []

        docs = self.db.scalars(select(Document).where(Document.user_id == user_id)).all()
        for d in docs:
            events.append(
                TimelineEvent(
                    id=d.id,
                    kind="document",
                    title=d.title,
                    subtitle=f"Uploaded {d.source_type.upper()} ({d.chunk_count} chunks)",
                    status=d.processing_status,
                    timestamp=d.created_at,
                )
            )

        nodes = self.repo.list_nodes(user_id=user_id)
        for n in nodes:
            if n.node_type == "document":
                continue
            events.append(
                TimelineEvent(
                    id=n.id,
                    kind="node",
                    title=n.label,
                    subtitle=f"{n.node_type.replace('_', ' ').title()} ({n.origin.replace('_', ' ')})",
                    status=n.status,
                    timestamp=n.created_at,
                )
            )

        memories = self.db.scalars(select(Memory).where(Memory.user_id == user_id)).all()
        for m in memories:
            events.append(
                TimelineEvent(
                    id=m.id,
                    kind="memory",
                    title=m.content[:90],
                    subtitle=f"Saved {m.memory_type} memory",
                    status="accepted",
                    timestamp=m.created_at,
                )
            )

        events.sort(key=lambda e: e.timestamp, reverse=True)
        return events[:limit]

    def get_activity_heatmap(self, user_id: str, days: int = 84) -> List[ActivityDay]:
        today = datetime.now(timezone.utc).date()
        start_date = today - timedelta(days=days - 1)
        counts: Counter[str] = Counter()

        for row in self.db.scalars(select(Document.created_at).where(Document.user_id == user_id)):
            counts[row.date().isoformat()] += 2
        for row in self.db.scalars(select(GraphNode.created_at).where(GraphNode.user_id == user_id)):
            counts[row.date().isoformat()] += 1
        for row in self.db.scalars(select(Memory.created_at).where(Memory.user_id == user_id)):
            counts[row.date().isoformat()] += 1

        result: List[ActivityDay] = []
        for offset in range(days):
            day = (start_date + timedelta(days=offset)).isoformat()
            result.append(ActivityDay(date=day, count=counts.get(day, 0)))
        return result

    # ------------------------------------------------------------------
    # Consolidation Helpers
    # ------------------------------------------------------------------
    def _consolidate_node(
        self,
        user_id: str,
        label: str,
        node_type: str,
        description: str,
        confidence: float,
        status_val: str,
        origin: str,
        existing_nodes: List[GraphNode],
        document_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> Tuple[GraphNode, bool]:
        """
        Semantic deduplication:
        Reuse an existing node when normalized labels match or embedding cosine
        similarity exceeds the configured threshold (default 0.86).
        """
        cleaned_label = label.strip()
        norm_label = cleaned_label.lower()
        cand_emb = self.embedding_service.embed_text(f"{cleaned_label}: {description}")

        for existing in existing_nodes:
            if existing.node_type == "document":
                continue
            if existing.label.strip().lower() == norm_label:
                return existing, True
            ex_emb = existing.embedding or self.embedding_service.embed_text(
                f"{existing.label}: {existing.description}"
            )
            if cosine_similarity(cand_emb, ex_emb) >= self.settings.graph_dedup_threshold:
                return existing, True

        created = self.repo.create_node(
            GraphNode(
                user_id=user_id,
                conversation_id=conversation_id,
                document_id=document_id,
                node_type=node_type,
                label=cleaned_label,
                description=description.strip(),
                status=status_val,
                origin=origin,
                confidence=confidence,
                embedding=cand_emb,
            )
        )
        return created, False

    def _upsert_edge(
        self,
        user_id: str,
        source_id: str,
        target_id: str,
        relationship_type: str,
        explanation: str,
        confidence: float,
        status_val: str,
        conversation_id: Optional[str] = None,
    ) -> GraphEdge:
        existing = self.repo.find_existing_edge(
            user_id=user_id,
            source_id=source_id,
            target_id=target_id,
            relationship_type=relationship_type,
        )
        if existing is not None:
            return existing
        return self.repo.create_edge(
            GraphEdge(
                user_id=user_id,
                conversation_id=conversation_id,
                source_node_id=source_id,
                target_node_id=target_id,
                relationship_type=relationship_type,
                explanation=explanation,
                confidence=confidence,
                status=status_val,
            )
        )

    def _find_best_chunk_for_label(
        self, label: str, chunks: List[DocumentChunk]
    ) -> Optional[DocumentChunk]:
        if not chunks:
            return None
        lower = label.lower()
        for c in chunks:
            if lower in c.content.lower():
                return c
        return chunks[0]

    def _serialize_node(
        self, node: GraphNode, degree: int = 0, evidence_count: Optional[int] = None
    ) -> GraphNodeRead:
        ev_count = evidence_count if evidence_count is not None else len(self.repo.list_evidence(node.id))
        return GraphNodeRead(
            id=node.id,
            user_id=node.user_id,
            conversation_id=node.conversation_id,
            document_id=node.document_id,
            node_type=node.node_type,
            label=node.label,
            description=node.description,
            status=node.status,
            origin=node.origin,
            confidence=node.confidence,
            position_x=node.position_x,
            position_y=node.position_y,
            degree=degree,
            evidence_count=ev_count,
            created_at=node.created_at,
            updated_at=node.updated_at,
        )

    def _serialize_graph(self, nodes: List[GraphNode], edges: List[GraphEdge]) -> GraphPayload:
        degree_map: Dict[str, int] = defaultdict(int)
        for e in edges:
            degree_map[e.source_node_id] += 1
            degree_map[e.target_node_id] += 1

        node_reads = [self._serialize_node(n, degree=degree_map[n.id]) for n in nodes]
        edge_reads = [GraphEdgeRead.model_validate(e) for e in edges]
        pending = sum(1 for n in nodes if n.status == "proposed") + sum(
            1 for e in edges if e.status == "proposed"
        )
        return GraphPayload(nodes=node_reads, edges=edge_reads, pending_proposals_count=pending)
