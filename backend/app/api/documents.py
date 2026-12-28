from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models.entities import Profile
from app.repositories.document_repository import DocumentRepository
from app.schemas.document import (
    DocumentDetailRead,
    DocumentRead,
    DocumentStatusRead,
    DocumentURLCreate,
)
from app.services.document_service import DocumentService
from app.workers.tasks import run_document_ingestion_task

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


@router.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: Optional[UploadFile] = File(default=None),
    url: Optional[str] = Form(default=None),
    title: Optional[str] = Form(default=None),
    author: Optional[str] = Form(default=None),
    conversation_id: Optional[str] = Form(default=None),
    sync: bool = Form(default=False),
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """Upload a PDF/TXT/MD file or ingest a web article URL."""
    service = DocumentService(db=db)

    if file is not None:
        raw_bytes = await file.read()
        doc, is_duplicate = service.create_from_upload(
            user_id=current_user.id,
            filename=file.filename or "upload.txt",
            raw_bytes=raw_bytes,
            title=title,
            author=author,
            conversation_id=conversation_id,
        )
    elif url:
        doc, is_duplicate = service.create_from_url(
            user_id=current_user.id,
            url=url,
            title=title,
            author=author,
            conversation_id=conversation_id,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either a file upload or a source URL.",
        )

    if not is_duplicate:
        if sync:
            doc = service.process_document(doc.id, current_user.id)
        else:
            background_tasks.add_task(run_document_ingestion_task, doc.id, current_user.id)

    return doc


@router.post("/url", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def ingest_url_json(
    payload: DocumentURLCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """JSON endpoint to submit a web article URL for ingestion."""
    service = DocumentService(db=db)
    doc, is_duplicate = service.create_from_url(
        user_id=current_user.id,
        url=payload.url,
        title=payload.title,
        author=payload.author,
        conversation_id=payload.conversation_id,
    )
    if not is_duplicate:
        background_tasks.add_task(run_document_ingestion_task, doc.id, current_user.id)
    return doc


@router.get("", response_model=List[DocumentRead])
def list_documents(
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = DocumentRepository(db)
    return repo.list_for_user(current_user.id)


@router.get("/{document_id}", response_model=DocumentDetailRead)
def get_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = DocumentRepository(db)
    doc = repo.get_for_user(document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


@router.get("/{document_id}/status", response_model=DocumentStatusRead)
def get_document_status(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    repo = DocumentRepository(db)
    doc = repo.get_for_user(document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentStatusRead(
        id=doc.id,
        processing_status=doc.processing_status,
        chunk_count=doc.chunk_count,
        error_message=doc.error_message,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    service = DocumentService(db=db)
    service.delete_document(document_id, current_user.id)
