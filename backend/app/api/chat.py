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
from app.services.rag_graph import build_rag_context_graph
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
    LangGraph-orchestrated Hybrid RAG + Multi-Layer Memory + Knowledge Graph chat endpoint.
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

    existing_msgs = conv_repo.list_messages(conversation_id)
    if not existing_msgs and conv.title in ("Untitled conversation", "New conversation"):
        conv_repo.update(conv, title=payload.message.strip()[:72])

    conv_repo.add_message(conversation_id=conversation_id, role="user", content=payload.message.strip())

    history = [
        {"role": m.role, "content": m.content}
        for m in existing_msgs[-settings.conversation_history_window :]
    ]

    attached_doc_ids = conv_repo.get_attached_document_ids(conversation_id)
    scope_doc_ids = payload.document_ids if payload.document_ids else (attached_doc_ids or None)

    strategy = (
        "hybrid_contextual_rerank"
        if payload.use_reranking
        else ("hybrid_contextual" if payload.use_contextual else "hybrid")
    )

    # Execute LangGraph context-assembly workflow (traced automatically in LangSmith)
    rag_graph = build_rag_context_graph(db=db, settings=settings)
    ctx_state = rag_graph.invoke(
        {
            "user_id": current_user.id,
            "conversation_id": conversation_id,
            "query": payload.message,
            "document_ids": scope_doc_ids,
            "history": history,
            "summary": conv.summary,
            "strategy": strategy,
        }
    )

    passages = ctx_state.get("passages", [])
    citations = ctx_state.get("citations", [])
    latency_ms = ctx_state.get("latency_ms", 0.0)
    rewritten_query = ctx_state.get("rewritten_query", payload.message)
    memory_strings = ctx_state.get("memory_strings", [])
    graph_strings = ctx_state.get("graph_strings", [])

    graph_service = GraphService(db=db, settings=settings)
    llm_service = LLMService(settings=settings)

    def _finalize_turn(full_answer: str):
        assistant_msg = conv_repo.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=full_answer,
            citations=citations,
            metadata_json={
                "strategy": strategy,
                "rewritten_query": rewritten_query,
                "latency_ms": latency_ms,
                "memories_used": len(memory_strings),
            },
        )
        proposals = graph_service.propose_from_chat_turn(
            user_id=current_user.id,
            conversation_id=conversation_id,
            query=payload.message,
            answer=full_answer,
            passages=passages,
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
                passages=passages,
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
            "latency_ms": latency_ms,
        }

    def event_stream():
        yield f"event: citations\ndata: {json.dumps({'citations': citations, 'latency_ms': latency_ms})}\n\n"
        collected: List[str] = []
        for token in llm_service.stream_grounded_answer(
            query=payload.message,
            passages=passages,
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
