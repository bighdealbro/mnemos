import time
from typing import Dict, List, Optional, Tuple

from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.entities import Document, DocumentChunk, RetrievalLog
from app.repositories.document_repository import DocumentRepository
from app.schemas.chat import RetrievalSearchResponse, RetrievedPassage
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService
from app.utils.text import tokenize_lexical
from app.utils.vectors import cosine_similarity

RRF_K = 60


class RetrievalService:
    """
    Hybrid Retrieval Engine supporting:
    - BM25 lexical search (exact phrases, names, historical/philosophical terms)
    - Vector semantic search (conceptual similarity)
    - Reciprocal Rank Fusion (RRF)
    - Contextualized chunks toggle
    - Optional reranking
    - Latency and retrieval logging for observability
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
        self.doc_repo = DocumentRepository(db)
        self.embedding_service = embedding_service or EmbeddingService(self.settings)
        self.llm_service = llm_service or LLMService(self.settings)

    def search(
        self,
        user_id: str,
        query: str,
        document_ids: Optional[List[str]] = None,
        conversation_id: Optional[str] = None,
        recent_messages: Optional[List[dict[str, str]]] = None,
        conversation_summary: str = "",
        strategy: str = "hybrid_contextual",
        top_k: Optional[int] = None,
        log_result: bool = True,
    ) -> RetrievalSearchResponse:
        start = time.perf_counter()
        k = top_k or self.settings.final_retrieved_passages

        rewritten = self.llm_service.rewrite_query(
            query=query,
            recent_messages=recent_messages,
            summary=conversation_summary,
        )

        chunks = self.doc_repo.list_chunks_for_user(user_id=user_id, document_ids=document_ids)
        if not chunks:
            elapsed = round((time.perf_counter() - start) * 1000, 2)
            return RetrievalSearchResponse(
                query=query,
                rewritten_query=rewritten,
                strategy=strategy,
                latency_ms=elapsed,
                passages=[],
            )

        doc_titles = self._load_doc_titles(user_id, {c.document_id for c in chunks})
        use_contextual = strategy in {"hybrid_contextual", "hybrid_contextual_rerank"}
        use_rerank = strategy == "hybrid_contextual_rerank"

        bm25_scores: Dict[str, float] = {}
        vector_scores: Dict[str, float] = {}
        bm25_rank: Dict[str, int] = {}
        vector_rank: Dict[str, int] = {}

        if strategy in {"bm25", "hybrid", "hybrid_contextual", "hybrid_contextual_rerank"}:
            bm25_ranked = self._bm25_search(rewritten, chunks, use_contextual=use_contextual)
            for rank, (chunk_id, score) in enumerate(
                bm25_ranked[: self.settings.bm25_candidates], start=1
            ):
                bm25_scores[chunk_id] = score
                bm25_rank[chunk_id] = rank

        if strategy in {"vector", "hybrid", "hybrid_contextual", "hybrid_contextual_rerank"}:
            vector_ranked = self._vector_search(rewritten, chunks, use_contextual=use_contextual)
            for rank, (chunk_id, score) in enumerate(
                vector_ranked[: self.settings.vector_candidates], start=1
            ):
                vector_scores[chunk_id] = score
                vector_rank[chunk_id] = rank

        chunk_map = {c.id: c for c in chunks}
        fused: List[Tuple[float, str]] = []

        if strategy == "bm25":
            for cid, score in bm25_scores.items():
                if score > 0:
                    fused.append((score, cid))
        elif strategy == "vector":
            for cid, score in vector_scores.items():
                fused.append((score, cid))
        else:
            candidate_ids = set(bm25_rank.keys()) | set(vector_rank.keys())
            for cid in candidate_ids:
                rrf = 0.0
                if cid in bm25_rank and bm25_scores.get(cid, 0.0) > 0:
                    rrf += 1.0 / (RRF_K + bm25_rank[cid])
                if cid in vector_rank:
                    rrf += 1.0 / (RRF_K + vector_rank[cid])
                fused.append((rrf, cid))

        fused.sort(key=lambda item: item[0], reverse=True)
        pool_limit = max(k * 2, 10) if use_rerank else k

        passages: List[RetrievedPassage] = []
        for score, cid in fused[:pool_limit]:
            c = chunk_map[cid]
            passages.append(
                RetrievedPassage(
                    chunk_id=c.id,
                    document_id=c.document_id,
                    document_title=doc_titles.get(c.document_id, "Untitled document"),
                    page_number=c.page_number,
                    section=c.section,
                    content=c.content,
                    contextual_content=c.contextual_content,
                    score=round(score, 5),
                    bm25_score=round(bm25_scores.get(cid, 0.0), 5),
                    vector_score=round(vector_scores.get(cid, 0.0), 5),
                )
            )

        if use_rerank:
            passages = self.llm_service.rerank_passages(rewritten, passages, top_k=k)
        else:
            passages = passages[:k]

        elapsed = round((time.perf_counter() - start) * 1000, 2)

        if log_result:
            log = RetrievalLog(
                user_id=user_id,
                conversation_id=conversation_id,
                query=query,
                rewritten_query=rewritten,
                strategy=strategy,
                retrieved_chunk_ids=[p.chunk_id for p in passages],
                latency_ms=elapsed,
            )
            self.db.add(log)
            self.db.commit()

        return RetrievalSearchResponse(
            query=query,
            rewritten_query=rewritten,
            strategy=strategy,
            latency_ms=elapsed,
            passages=passages,
        )

    def _bm25_search(
        self, query: str, chunks: List[DocumentChunk], use_contextual: bool
    ) -> List[Tuple[str, float]]:
        query_tokens = tokenize_lexical(query)
        if not query_tokens:
            return []

        corpus = [
            tokenize_lexical(c.contextual_content if use_contextual else c.content) or ["empty"]
            for c in chunks
        ]
        bm25 = BM25Okapi(corpus)
        scores = bm25.get_scores(query_tokens)
        ranked = [(chunks[i].id, float(scores[i])) for i in range(len(chunks))]
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked

    def _vector_search(
        self, query: str, chunks: List[DocumentChunk], use_contextual: bool
    ) -> List[Tuple[str, float]]:
        query_vec = self.embedding_service.embed_text(query)
        ranked: List[Tuple[str, float]] = []
        for c in chunks:
            emb = c.embedding
            if not emb:
                emb = self.embedding_service.embed_text(
                    c.contextual_content if use_contextual else c.content
                )
            sim = cosine_similarity(query_vec, emb)
            ranked.append((c.id, float(sim)))
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked

    def _load_doc_titles(self, user_id: str, doc_ids: set[str]) -> Dict[str, str]:
        if not doc_ids:
            return {}
        docs = (
            self.db.query(Document.id, Document.title)
            .filter(Document.user_id == user_id, Document.id.in_(list(doc_ids)))
            .all()
        )
        return {row[0]: row[1] for row in docs}
