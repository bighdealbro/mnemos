from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models.entities import Profile
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.document_repository import DocumentRepository
from app.schemas.conversation import (
    ConversationCreate,
    ConversationRead,
    ConversationUpdate,
    MessageRead,
)

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


def _serialize_conversation(repo: ConversationRepository, conv) -> ConversationRead:
    doc_ids = repo.get_attached_document_ids(conv.id)
    messages = repo.list_messages(conv.id)
    return ConversationRead(
        id=conv.id,
        user_id=conv.user_id,
        title=conv.title,
        summary=conv.summary,
        document_ids=doc_ids,
        message_count=len(messages),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.get("", response_model=List[ConversationRead])
def list_conversations(
    q: Optional[str] = Query(default=None, description="Search conversation titles and summaries"),
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = ConversationRepository(db)
    convs = repo.list_for_user(user_id=current_user.id, query=q)
    return [_serialize_conversation(repo, c) for c in convs]


@router.post("", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = ConversationRepository(db)
    conv = repo.create(
        user_id=current_user.id,
        title=payload.title.strip(),
        document_ids=payload.document_ids,
    )
    return _serialize_conversation(repo, conv)


@router.get("/{conversation_id}", response_model=ConversationRead)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = ConversationRepository(db)
    conv = repo.get_for_user(conversation_id, current_user.id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return _serialize_conversation(repo, conv)


@router.patch("/{conversation_id}", response_model=ConversationRead)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = ConversationRepository(db)
    conv = repo.get_for_user(conversation_id, current_user.id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    conv = repo.update(conv, title=payload.title, summary=payload.summary)
    return _serialize_conversation(repo, conv)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = ConversationRepository(db)
    conv = repo.get_for_user(conversation_id, current_user.id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    repo.delete(conv)


@router.get("/{conversation_id}/messages", response_model=List[MessageRead])
def list_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = ConversationRepository(db)
    conv = repo.get_for_user(conversation_id, current_user.id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return repo.list_messages(conversation_id)


@router.post("/{conversation_id}/documents/{document_id}", status_code=status.HTTP_200_OK)
def attach_document_to_conversation(
    conversation_id: str,
    document_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    conv_repo = ConversationRepository(db)
    doc_repo = DocumentRepository(db)

    conv = conv_repo.get_for_user(conversation_id, current_user.id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    doc = doc_repo.get_for_user(document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    conv_repo.attach_document(conv.id, doc.id)
    return {"conversation_id": conv.id, "document_id": doc.id, "attached": True}
