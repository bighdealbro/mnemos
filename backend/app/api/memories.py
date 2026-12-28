from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models.entities import Profile
from app.schemas.memory import MemoryCreate, MemoryRead, MemoryUpdate
from app.services.memory_service import MemoryService

router = APIRouter(prefix="/api/v1/memories", tags=["memories"])


@router.get("", response_model=List[MemoryRead])
def list_memories(
    memory_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return MemoryService(db=db).list_memories(current_user.id, memory_type=memory_type)


@router.post("", response_model=MemoryRead, status_code=status.HTTP_201_CREATED)
def create_memory(
    payload: MemoryCreate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return MemoryService(db=db).create_memory(
        user_id=current_user.id,
        memory_type=payload.memory_type,
        content=payload.content,
        conversation_id=payload.conversation_id,
    )


@router.patch("/{memory_id}", response_model=MemoryRead)
def update_memory(
    memory_id: str,
    payload: MemoryUpdate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    return MemoryService(db=db).update_memory(
        memory_id=memory_id,
        user_id=current_user.id,
        content=payload.content,
        memory_type=payload.memory_type,
    )


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    memory_id: str,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    MemoryService(db=db).delete_memory(memory_id=memory_id, user_id=current_user.id)
