from typing import List, Optional, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.entities import GraphEdge, GraphNode, NodeEvidence


class GraphRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_nodes(
        self,
        user_id: str,
        conversation_id: Optional[str] = None,
        include_rejected: bool = False,
        document_ids: Optional[List[str]] = None,
    ) -> List[GraphNode]:
        stmt = select(GraphNode).where(GraphNode.user_id == user_id)
        if not include_rejected:
            stmt = stmt.where(GraphNode.status != "rejected")
        if conversation_id is not None:
            filters = [GraphNode.conversation_id == conversation_id]
            if document_ids:
                filters.append(GraphNode.document_id.in_(document_ids))
            stmt = stmt.where(or_(*filters))
        return list(self.db.scalars(stmt.order_by(GraphNode.created_at.asc())).all())

    def list_edges(
        self,
        user_id: str,
        node_ids: Optional[List[str]] = None,
        include_rejected: bool = False,
    ) -> List[GraphEdge]:
        stmt = select(GraphEdge).where(GraphEdge.user_id == user_id)
        if not include_rejected:
            stmt = stmt.where(GraphEdge.status != "rejected")
        if node_ids is not None:
            if not node_ids:
                return []
            stmt = stmt.where(
                GraphEdge.source_node_id.in_(node_ids),
                GraphEdge.target_node_id.in_(node_ids),
            )
        return list(self.db.scalars(stmt.order_by(GraphEdge.created_at.asc())).all())

    def get_node(self, node_id: str, user_id: str) -> Optional[GraphNode]:
        stmt = select(GraphNode).where(GraphNode.id == node_id, GraphNode.user_id == user_id)
        return self.db.scalar(stmt)

    def get_edge(self, edge_id: str, user_id: str) -> Optional[GraphEdge]:
        stmt = select(GraphEdge).where(GraphEdge.id == edge_id, GraphEdge.user_id == user_id)
        return self.db.scalar(stmt)

    def find_existing_edge(
        self, user_id: str, source_id: str, target_id: str, relationship_type: str
    ) -> Optional[GraphEdge]:
        stmt = select(GraphEdge).where(
            GraphEdge.user_id == user_id,
            GraphEdge.source_node_id == source_id,
            GraphEdge.target_node_id == target_id,
            GraphEdge.relationship_type == relationship_type,
        )
        return self.db.scalar(stmt)

    def create_node(self, node: GraphNode) -> GraphNode:
        self.db.add(node)
        self.db.commit()
        self.db.refresh(node)
        return node

    def create_edge(self, edge: GraphEdge) -> GraphEdge:
        self.db.add(edge)
        self.db.commit()
        self.db.refresh(edge)
        return edge

    def add_evidence(self, evidence: NodeEvidence) -> NodeEvidence:
        self.db.add(evidence)
        self.db.commit()
        self.db.refresh(evidence)
        return evidence

    def list_evidence(self, node_id: str) -> List[NodeEvidence]:
        stmt = (
            select(NodeEvidence)
            .where(NodeEvidence.node_id == node_id)
            .order_by(NodeEvidence.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_graph_for_conversation(
        self, user_id: str, conversation_id: str, document_ids: List[str]
    ) -> Tuple[List[GraphNode], List[GraphEdge]]:
        nodes = self.list_nodes(
            user_id=user_id,
            conversation_id=conversation_id,
            document_ids=document_ids,
        )
        node_ids = [n.id for n in nodes]
        edges = self.list_edges(user_id=user_id, node_ids=node_ids)
        return nodes, edges
