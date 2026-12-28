import json
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.dependencies import get_current_user
from app.models.entities import Profile
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.chat import ChatRequest, RetrievalSearchRequest, RetrievalSearchResponse
from app.services.graph_service import GraphService
from app.services.llm_service import LLMService
from app.services.memory_service import MemoryService
from app.services.retrieval_service import RetrievalService
from app.workers.tasks import run_memory_consolidation_task

router = APIRouter(prefix="/api/v1", tags=["chat"])


@router.post("/retrieval/search", response_model=RetrievalSearchResponse)
def retrieval_search(
    payload: RetrievalSearchRequest,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    service = RetrievalService(db=db)
    return service.search(
        user_id=current_user.id,
        query=payload.query,
        document_ids=payload.document_ids,
        conversation_id=payload.conversation_id,
        strategy=payload.strategy,
        top_k=payload.top_k,
    )


@router.post("/conversations/{conversation_id}/chat")
def chat_in_conversation(
    conversation_id: str,
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """
    Hybrid RAG + Multi-Layer Memory + Knowledge Graph chat endpoint.
    Streams Server-Sent Events (SSE) with events:
      - `citations`: retrieved supporting passages
      - `token`: incremental answer chunks
      - `proposals`: proposed graph discoveries or cross-document links
      - `done`: persisted assistant message metadata
    """
    settings = get_settings()
    conv_repo = ConversationRepository(db)
    conv = conv_repo.get_for_user(conversation_id, current_user.id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    # Auto-title new conversations from the first user prompt
    existing_msgs = conv_repo.list_messages(conversation_id)
    if not existing_msgs and conv.title in ("Untitled conversation", "New conversation"):
        conv_repo.update(conv, title=payload.message.strip()[:72])

    # Persist user message
    conv_repo.add_message(conversation_id=conversation_id, role="user", content=payload.message.strip())

    # Assemble recent history (short-term memory)
    history = [
        {"role": m.role, "content": m.content}
        for m in existing_msgs[-settings.conversation_history_window :]
    ]

    # Determine document scope: explicit request -> conversation attached -> all user documents
    attached_doc_ids = conv_repo.get_attached_document_ids(conversation_id)
    scope_doc_ids = payload.document_ids if payload.document_ids else (attached_doc_ids or None)

    strategy = (
        "hybrid_contextual_rerank"
        if payload.use_reranking
        else ("hybrid_contextual" if payload.use_contextual else "hybrid")
    )

    retrieval_service = RetrievalService(db=db, settings=settings)
    retrieval = retrieval_service.search(
        user_id=current_user.id,
        query=payload.message,
        document_ids=scope_doc_ids,
        conversation_id=conversation_id,
        recent_messages=history,
        conversation_summary=conv.summary,
        strategy=strategy,
    )

    memory_service = MemoryService(db=db, settings=settings)
    relevant_memories = memory_service.retrieve_relevant_memories(
        user_id=current_user.id, query=retrieval.rewritten_query, top_k=5
    )
    memory_strings = [f"[{m.memory_type}] {m.content}" for m in relevant_memories]

    graph_service = GraphService(db=db, settings=settings)
    relevant_nodes = graph_service.find_relevant_nodes(
        user_id=current_user.id, query=retrieval.rewritten_query, top_k=6
    )
    graph_strings = [f"{n.label} ({n.node_type}): {n.description}" for n in relevant_nodes]

    citations: List[dict] = [
        {
            "chunk_id": p.chunk_id,
            "document_id": p.document_id,
            "document_title": p.document_title,
            "page_number": p.page_number,
            "section": p.section,
            "excerpt": p.content[:280],
            "score": p.score,
        }
        for p in retrieval.passages
    ]

    llm_service = LLMService(settings=settings)

    def _finalize_turn(full_answer: str):
        assistant_msg = conv_repo.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=full_answer,
            citations=citations,
            metadata_json={
                "strategy": strategy,
                "rewritten_query": retrieval.rewritten_query,
                "latency_ms": retrieval.latency_ms,
                "memories_used": len(memory_strings),
            },
        )
        proposals = graph_service.propose_from_chat_turn(
            user_id=current_user.id,
            conversation_id=conversation_id,
            query=payload.message,
            answer=full_answer,
            passages=retrieval.passages,
            message_id=assistant_msg.id,
        )
        updated_history = history + [
            {"role": "user", "content": payload.message},
            {"role": "assistant", "content": full_answer},
        ]
        background_tasks.add_task(
            run_memory_consolidation_task,
            current_user.id,
            conversation_id,
            updated_history,
        )
        return assistant_msg, proposals

    if not payload.stream:
        chunks = list(
            llm_service.stream_grounded_answer(
                query=payload.message,
                passages=retrieval.passages,
                history=history,
                summary=conv.summary,
                memories=memory_strings,
                graph_context=graph_strings,
                preferences=current_user.preferences,
            )
        )
        full_answer = "".join(chunks)
        assistant_msg, proposals = _finalize_turn(full_answer)
        return {
            "message_id": assistant_msg.id,
            "content": full_answer,
            "citations": citations,
            "proposals": proposals,
            "latency_ms": retrieval.latency_ms,
        }

    def event_stream():
        yield f"event: citations\ndata: {json.dumps({'citations': citations, 'latency_ms': retrieval.latency_ms})}\n\n"
        collected: List[str] = []
        for token in llm_service.stream_grounded_answer(
            query=payload.message,
            passages=retrieval.passages,
            history=history,
            summary=conv.summary,
            memories=memory_strings,
            graph_context=graph_strings,
            preferences=current_user.preferences,
        ):
            collected.append(token)
            yield f"event: token\ndata: {json.dumps({'text': token})}\n\n"

        full_answer = "".join(collected)
        assistant_msg, proposals = _finalize_turn(full_answer)
        if proposals:
            yield f"event: proposals\ndata: {json.dumps({'proposals': proposals})}\n\n"
        yield f"event: done\ndata: {json.dumps({'message_id': assistant_msg.id})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
