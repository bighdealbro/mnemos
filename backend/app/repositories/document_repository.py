from typing import List, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.entities import Document, DocumentChunk


class DocumentRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_for_user(self, user_id: str) -> List[Document]:
        stmt = (
            select(Document)
            .where(Document.user_id == user_id)
            .order_by(desc(Document.created_at))
        )
        return list(self.db.scalars(stmt).all())

    def get_for_user(self, document_id: str, user_id: str) -> Optional[Document]:
        stmt = select(Document).where(Document.id == document_id, Document.user_id == user_id)
        return self.db.scalar(stmt)

    def get_by_checksum(self, user_id: str, checksum: str) -> Optional[Document]:
        stmt = select(Document).where(Document.user_id == user_id, Document.checksum == checksum)
        return self.db.scalar(stmt)

    def create(self, **kwargs) -> Document:
        doc = Document(**kwargs)
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def delete(self, doc: Document) -> None:
        self.db.delete(doc)
        self.db.commit()

    def replace_chunks(self, doc: Document, chunks: List[DocumentChunk]) -> None:
        # Idempotent chunk write: clear previous chunks for this document if re-ingesting
        existing = self.db.scalars(
            select(DocumentChunk).where(DocumentChunk.document_id == doc.id)
        ).all()
        for item in existing:
            self.db.delete(item)
        self.db.flush()

        for chunk in chunks:
            self.db.add(chunk)
        doc.chunk_count = len(chunks)
        self.db.commit()

    def list_chunks_for_user(
        self, user_id: str, document_ids: Optional[List[str]] = None
    ) -> List[DocumentChunk]:
        stmt = select(DocumentChunk).where(DocumentChunk.user_id == user_id)
        if document_ids:
            stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))
        return list(self.db.scalars(stmt).all())
