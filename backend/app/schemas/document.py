from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class DocumentURLCreate(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    title: Optional[str] = Field(default=None, max_length=500)
    author: Optional[str] = Field(default=None, max_length=255)
    conversation_id: Optional[str] = None


class DocumentChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    content: str
    contextual_content: str
    page_number: Optional[int] = None
    section: Optional[str] = None
    chunk_index: int
    token_count: int


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    title: str
    author: Optional[str] = None
    source_type: str
    source_url: Optional[str] = None
    filename: Optional[str] = None
    topics: List[str] = Field(default_factory=list)
    processing_status: str
    error_message: Optional[str] = None
    chunk_count: int
    checksum: str
    created_at: datetime
    updated_at: datetime


class DocumentDetailRead(DocumentRead):
    chunks: List[DocumentChunkRead] = Field(default_factory=list)


class DocumentStatusRead(BaseModel):
    id: str
    processing_status: str
    chunk_count: int
    error_message: Optional[str] = None
