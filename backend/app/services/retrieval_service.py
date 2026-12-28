import time
from typing import Dict, List, Optional, Tuple

from rank_bm25 import BM25Okapi
from sqlalchemy import text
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
    - Native PostgreSQL pgvector HNSW cosine similarity + PostgreSQL FTS GIN search
      when connected to Supabase Postgres
    - Deterministic Python BM25Okapi + cosine similarity fallback on SQLite
    - Reciprocal Rank Fusion (RRF), contextualized chunks, optional reranking, and logging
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

    def _is_postgres_session(self) -> bool:
        bind = self.db.get_bind()
        return bind is not None and bind.dialect.name == "postgresql"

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

        use_contextual = strategy in {"hybrid_contextual", "hybrid_contextual_rerank"}
        use_rerank = strategy == "hybrid_contextual_rerank"

        bm25_scores: Dict[str, float] = {}
        vector_scores: Dict[str, float] = {}
        bm25_rank: Dict[str, int] = {}
        vector_rank: Dict[str, int] = {}
        chunk_map: Dict[str, DocumentChunk] = {}

        if self._is_postgres_session():
            if strategy in {"bm25", "hybrid", "hybrid_contextual", "hybrid_contextual_rerank"}:
                pg_fts = self._postgres_fts_search(
                    user_id=user_id,
                    query=rewritten,
                    document_ids=document_ids,
                    limit=self.settings.bm25_candidates,
                )
                for rank, (chunk_id, score) in enumerate(pg_fts, start=1):
                    bm25_scores[chunk_id] = score
                    bm25_rank[chunk_id] = rank

            if strategy in {"vector", "hybrid", "hybrid_contextual", "hybrid_contextual_rerank"}:
                pg_vec = self._postgres_pgvector_search(
                    user_id=user_id,
                    query=rewritten,
                    document_ids=document_ids,
                    limit=self.settings.vector_candidates,
                )
                for rank, (chunk_id, score) in enumerate(pg_vec, start=1):
                    vector_scores[chunk_id] = score
                    vector_rank[chunk_id] = rank

            candidate_ids = list(set(bm25_rank.keys()) | set(vector_rank.keys()))
            if not candidate_ids:
                elapsed = round((time.perf_counter() - start) * 1000, 2)
                return RetrievalSearchResponse(
                    query=query,
                    rewritten_query=rewritten,
                    strategy=strategy,
                    latency_ms=elapsed,
                    passages=[],
                )
            loaded = (
                self.db.query(DocumentChunk)
                .filter(DocumentChunk.id.in_(candidate_ids))
                .all()
            )
            chunk_map = {str(c.id): c for c in loaded}
        else:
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
            chunk_map = {c.id: c for c in chunks}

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

        doc_titles = self._load_doc_titles(
            user_id, {str(c.document_id) for c in chunk_map.values()}
        )

        fused: List[Tuple[float, str]] = []
        if strategy == "bm25":
            for cid, score in bm25_scores.items():
                if score > 0 and cid in chunk_map:
                    fused.append((score, cid))
        elif strategy == "vector":
            for cid, score in vector_scores.items():
                if cid in chunk_map:
                    fused.append((score, cid))
        else:
            candidate_ids = set(bm25_rank.keys()) | set(vector_rank.keys())
            for cid in candidate_ids:
                if cid not in chunk_map:
                    continue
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
                    chunk_id=str(c.id),
                    document_id=str(c.document_id),
                    document_title=doc_titles.get(str(c.document_id), "Untitled document"),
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

    def _postgres_pgvector_search(
        self,
        user_id: str,
        query: str,
        document_ids: Optional[List[str]],
        limit: int,
    ) -> List[Tuple[str, float]]:
        """Native pgvector HNSW cosine similarity query inside Supabase Postgres."""
        query_vec = self.embedding_service.embed_text(query)
        vec_literal = "[" + ",".join(f"{v:.6f}" for v in query_vec) + "]"

        if document_ids:
            sql = text(
                """
                SELECT id::text, 1 - (embedding <=> CAST(:qvec AS extensions.vector)) AS score
                FROM public.document_chunks
                WHERE user_id = CAST(:uid AS uuid)
                  AND document_id = ANY(CAST(:doc_ids AS uuid[]))
                  AND embedding IS NOT NULL
                ORDER BY embedding <=> CAST(:qvec AS extensions.vector)
                LIMIT :lim
                """
            )
            rows = self.db.execute(
                sql, {"qvec": vec_literal, "uid": user_id, "doc_ids": document_ids, "lim": limit}
            ).fetchall()
        else:
            sql = text(
                """
                SELECT id::text, 1 - (embedding <=> CAST(:qvec AS extensions.vector)) AS score
                FROM public.document_chunks
                WHERE user_id = CAST(:uid AS uuid)
                  AND embedding IS NOT NULL
                ORDER BY embedding <=> CAST(:qvec AS extensions.vector)
                LIMIT :lim
                """
            )
            rows = self.db.execute(sql, {"qvec": vec_literal, "uid": user_id, "lim": limit}).fetchall()

        return [(str(r[0]), float(r[1])) for r in rows]

    def _postgres_fts_search(
        self,
        user_id: str,
        query: str,
        document_ids: Optional[List[str]],
        limit: int,
    ) -> List[Tuple[str, float]]:
        """Native PostgreSQL GIN Full-Text Search over `document_chunks.fts`."""
        if document_ids:
            sql = text(
                """
                SELECT id::text, ts_rank_cd(fts, websearch_to_tsquery('english', :q)) AS score
                FROM public.document_chunks
                WHERE user_id = CAST(:uid AS uuid)
                  AND document_id = ANY(CAST(:doc_ids AS uuid[]))
                  AND fts @@ websearch_to_tsquery('english', :q)
                ORDER BY score DESC
                LIMIT :lim
                """
            )
            rows = self.db.execute(
                sql, {"q": query, "uid": user_id, "doc_ids": document_ids, "lim": limit}
            ).fetchall()
        else:
            sql = text(
                """
                SELECT id::text, ts_rank_cd(fts, websearch_to_tsquery('english', :q)) AS score
                FROM public.document_chunks
                WHERE user_id = CAST(:uid AS uuid)
                  AND fts @@ websearch_to_tsquery('english', :q)
                ORDER BY score DESC
                LIMIT :lim
                """
            )
            rows = self.db.execute(sql, {"q": query, "uid": user_id, "lim": limit}).fetchall()

        return [(str(r[0]), float(r[1])) for r in rows]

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
        return {str(row[0]): row[1] for row in docs}
