from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    display_name: str
    preferences: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ProfileUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=255)
    preferences: Optional[dict[str, Any]] = None


class DevSessionRequest(BaseModel):
    email: EmailStr = "scholar@mnemos.local"
    display_name: str = "Scholar"


class DevSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    profile: ProfileRead
