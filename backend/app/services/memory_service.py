from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.entities import Conversation, Memory
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService
from app.utils.vectors import cosine_similarity


class MemoryService:
    """
    Manages the four layers of Mnemos memory:
    1. Short-term memory (conversation window)
    2. Conversation memory (rolling conversation summary)
    3. Long-term user memory (preferences, interests, saved insights, open questions)
    4. Knowledge memory (delegated to GraphService)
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
        self.embedding_service = embedding_service or EmbeddingService(self.settings)
        self.llm_service = llm_service or LLMService(self.settings)

    def list_memories(self, user_id: str, memory_type: Optional[str] = None) -> List[Memory]:
        stmt = select(Memory).where(Memory.user_id == user_id).order_by(desc(Memory.updated_at))
        if memory_type:
            stmt = stmt.where(Memory.memory_type == memory_type)
        return list(self.db.scalars(stmt).all())

    def create_memory(
        self,
        user_id: str,
        memory_type: str,
        content: str,
        conversation_id: Optional[str] = None,
    ) -> Memory:
        cleaned = content.strip()
        emb = self.embedding_service.embed_text(cleaned)
        # Avoid storing near-duplicate memories
        existing = self.list_memories(user_id=user_id, memory_type=memory_type)
        for mem in existing:
            if mem.content.strip().lower() == cleaned.lower() or cosine_similarity(emb, mem.embedding) >= 0.92:
                return mem

        memory = Memory(
            user_id=user_id,
            conversation_id=conversation_id,
            memory_type=memory_type,
            content=cleaned,
            embedding=emb,
        )
        self.db.add(memory)
        self.db.commit()
        self.db.refresh(memory)
        return memory

    def update_memory(
        self,
        memory_id: str,
        user_id: str,
        content: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> Memory:
        mem = self.db.scalar(
            select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id)
        )
        if mem is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
        if memory_type is not None:
            mem.memory_type = memory_type
        if content is not None:
            mem.content = content.strip()
            mem.embedding = self.embedding_service.embed_text(mem.content)
        self.db.commit()
        self.db.refresh(mem)
        return mem

    def delete_memory(self, memory_id: str, user_id: str) -> None:
        mem = self.db.scalar(
            select(Memory).where(Memory.id == memory_id, Memory.user_id == user_id)
        )
        if mem is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
        self.db.delete(mem)
        self.db.commit()

    def retrieve_relevant_memories(
        self,
        user_id: str,
        query: str,
        top_k: int = 5,
        min_similarity: float = 0.12,
    ) -> List[Memory]:
        memories = self.list_memories(user_id=user_id)
        if not memories:
            return []

        q_vec = self.embedding_service.embed_text(query)
        scored: List[tuple[float, Memory]] = []
        for mem in memories:
            # Always keep explicit user preferences handy with a small baseline boost
            sim = cosine_similarity(q_vec, mem.embedding or self.embedding_service.embed_text(mem.content))
            boost = 0.15 if mem.memory_type == "preference" else 0.0
            total = sim + boost
            if total >= min_similarity:
                scored.append((total, mem))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [m for _, m in scored[:top_k]]

    def update_conversation_memory(
        self,
        user_id: str,
        conversation_id: str,
        messages: List[dict[str, str]],
    ) -> None:
        conv = self.db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )
        if conv is None or not messages:
            return

        # Update rolling summary every couple of turns
        if len(messages) >= 2:
            conv.summary = self.llm_service.summarize_conversation(
                messages=messages,
                previous_summary=conv.summary,
            )
            self.db.commit()

        existing = [m.content for m in self.list_memories(user_id=user_id)]
        candidates = self.llm_service.extract_memories(messages=messages, existing_memories=existing)
        for item in candidates:
            self.create_memory(
                user_id=user_id,
                memory_type=item["memory_type"],
                content=item["content"],
                conversation_id=conversation_id,
            )
