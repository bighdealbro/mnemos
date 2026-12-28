from typing import List, Optional

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.models.entities import Conversation, ConversationDocument, Document, Message


class ConversationRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_for_user(self, user_id: str, query: Optional[str] = None) -> List[Conversation]:
        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(desc(Conversation.updated_at))
        )
        if query:
            pattern = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    Conversation.title.ilike(pattern),
                    Conversation.summary.ilike(pattern),
                )
            )
        return list(self.db.scalars(stmt).all())

    def get_for_user(self, conversation_id: str, user_id: str) -> Optional[Conversation]:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
        return self.db.scalar(stmt)

    def create(self, user_id: str, title: str, document_ids: List[str] | None = None) -> Conversation:
        conv = Conversation(user_id=user_id, title=title)
        self.db.add(conv)
        self.db.flush()
        if document_ids:
            for doc_id in document_ids:
                doc = self.db.scalar(
                    select(Document).where(Document.id == doc_id, Document.user_id == user_id)
                )
                if doc:
                    self.db.merge(ConversationDocument(conversation_id=conv.id, document_id=doc.id))
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def update(
        self, conv: Conversation, title: Optional[str] = None, summary: Optional[str] = None
    ) -> Conversation:
        if title is not None:
            conv.title = title
        if summary is not None:
            conv.summary = summary
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def delete(self, conv: Conversation) -> None:
        self.db.delete(conv)
        self.db.commit()

    def attach_document(self, conversation_id: str, document_id: str) -> None:
        link = self.db.get(ConversationDocument, (conversation_id, document_id))
        if link is None:
            self.db.add(ConversationDocument(conversation_id=conversation_id, document_id=document_id))
            self.db.commit()

    def get_attached_document_ids(self, conversation_id: str) -> List[str]:
        stmt = select(ConversationDocument.document_id).where(
            ConversationDocument.conversation_id == conversation_id
        )
        return list(self.db.scalars(stmt).all())

    def list_messages(self, conversation_id: str, limit: Optional[int] = None) -> List[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        messages = list(self.db.scalars(stmt).all())
        if limit is not None and len(messages) > limit:
            return messages[-limit:]
        return messages

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        citations: list[dict] | None = None,
        metadata_json: dict | None = None,
    ) -> Message:
        msg = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            citations=citations or [],
            metadata_json=metadata_json or {},
        )
        self.db.add(msg)
        self.db.commit()
        self.db.refresh(msg)
        return msg
