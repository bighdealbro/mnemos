from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

MemoryType = Literal["conversation", "preference", "insight", "question", "interest"]


class MemoryCreate(BaseModel):
    conversation_id: Optional[str] = None
    memory_type: MemoryType = "insight"
    content: str = Field(min_length=1, max_length=4000)


class MemoryUpdate(BaseModel):
    memory_type: Optional[MemoryType] = None
    content: Optional[str] = Field(default=None, min_length=1, max_length=4000)


class MemoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    conversation_id: Optional[str] = None
    memory_type: str
    content: str
    created_at: datetime
    updated_at: datetime
