from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    document_ids: Optional[List[str]] = None
    use_contextual: bool = True
    use_reranking: bool = False
    stream: bool = True


class RetrievalSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    document_ids: Optional[List[str]] = None
    conversation_id: Optional[str] = None
    strategy: Literal[
        "bm25",
        "vector",
        "hybrid",
        "hybrid_contextual",
        "hybrid_contextual_rerank",
    ] = "hybrid_contextual"
    top_k: int = Field(default=6, ge=1, le=25)


class RetrievedPassage(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    page_number: Optional[int] = None
    section: Optional[str] = None
    content: str
    contextual_content: str
    score: float
    bm25_score: float = 0.0
    vector_score: float = 0.0


class RetrievalSearchResponse(BaseModel):
    query: str
    rewritten_query: str
    strategy: str
    latency_ms: float
    passages: List[RetrievedPassage]
