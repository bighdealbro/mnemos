"""
LangGraph RAG + Memory + Knowledge Graph Context Assembly Pipeline.

Graph flow:
  START -> retrieve_passages -> load_memory_and_graph -> END

Automatically traced by LangSmith when LANGSMITH_TRACING=true.
"""

from typing import Any, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.schemas.chat import RetrievedPassage
from app.services.graph_service import GraphService
from app.services.memory_service import MemoryService
from app.services.retrieval_service import RetrievalService


class RagContextState(TypedDict, total=False):
    user_id: str
    conversation_id: str
    query: str
    document_ids: Optional[List[str]]
    history: List[dict[str, str]]
    summary: str
    strategy: str
    rewritten_query: str
    passages: List[RetrievedPassage]
    citations: List[dict[str, Any]]
    latency_ms: float
    memory_strings: List[str]
    graph_strings: List[str]


def build_rag_context_graph(db: Session, settings: Settings | None = None):
    cfg = settings or get_settings()
    retrieval_service = RetrievalService(db=db, settings=cfg)
    memory_service = MemoryService(db=db, settings=cfg)
    graph_service = GraphService(db=db, settings=cfg)

    def retrieve_passages(state: RagContextState) -> RagContextState:
        result = retrieval_service.search(
            user_id=state["user_id"],
            query=state["query"],
            document_ids=state.get("document_ids"),
            conversation_id=state["conversation_id"],
            recent_messages=state.get("history") or [],
            conversation_summary=state.get("summary") or "",
            strategy=state.get("strategy", "hybrid_contextual"),
        )
        citations = [
            {
                "chunk_id": p.chunk_id,
                "document_id": p.document_id,
                "document_title": p.document_title,
                "page_number": p.page_number,
                "section": p.section,
                "excerpt": p.content[:280],
                "score": p.score,
            }
            for p in result.passages
        ]
        return {
            "rewritten_query": result.rewritten_query,
            "passages": result.passages,
            "citations": citations,
            "latency_ms": result.latency_ms,
        }

    def load_memory_and_graph(state: RagContextState) -> RagContextState:
        search_q = state.get("rewritten_query") or state["query"]
        memories = memory_service.retrieve_relevant_memories(
            user_id=state["user_id"], query=search_q, top_k=5
        )
        nodes = graph_service.find_relevant_nodes(
            user_id=state["user_id"], query=search_q, top_k=6
        )
        return {
            "memory_strings": [f"[{m.memory_type}] {m.content}" for m in memories],
            "graph_strings": [f"{n.label} ({n.node_type}): {n.description}" for n in nodes],
        }

    workflow = StateGraph(RagContextState)
    workflow.add_node("retrieve_passages", retrieve_passages)
    workflow.add_node("load_memory_and_graph", load_memory_and_graph)
    workflow.add_edge(START, "retrieve_passages")
    workflow.add_edge("retrieve_passages", "load_memory_and_graph")
    workflow.add_edge("load_memory_and_graph", END)
    return workflow.compile()
