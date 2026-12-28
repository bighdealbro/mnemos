from typing import List

from app.db import session_scope
from app.services.document_service import DocumentService
from app.services.memory_service import MemoryService


def run_document_ingestion_task(document_id: str, user_id: str) -> None:
    """Background task executing parsing, chunking, embedding, and graph concept extraction."""
    with session_scope() as db:
        service = DocumentService(db=db)
        service.process_document(document_id=document_id, user_id=user_id)


def run_memory_consolidation_task(
    user_id: str, conversation_id: str, messages: List[dict[str, str]]
) -> None:
    """Background task updating conversation summary and durable user memories."""
    with session_scope() as db:
        service = MemoryService(db=db)
        service.update_conversation_memory(
            user_id=user_id,
            conversation_id=conversation_id,
            messages=messages,
        )
