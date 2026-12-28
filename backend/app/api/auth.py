import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.dependencies import get_current_user
from app.models.entities import Profile
from app.schemas.auth import DevSessionRequest, DevSessionResponse, ProfileRead, ProfileUpdate
from app.utils.security import create_dev_token

router = APIRouter(prefix="/api/v1", tags=["auth"])


@router.get("/profile", response_model=ProfileRead)
def get_profile(current_user: Profile = Depends(get_current_user)):
    return current_user


@router.patch("/profile", response_model=ProfileRead)
def update_profile(
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    if payload.display_name is not None:
        current_user.display_name = payload.display_name.strip()
    if payload.preferences is not None:
        merged = dict(current_user.preferences or {})
        merged.update(payload.preferences)
        current_user.preferences = merged
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/auth/dev-session", response_model=DevSessionResponse)
def create_local_dev_session(
    payload: DevSessionRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Convenience session endpoint for local development when Supabase Auth is not configured."""
    if not settings.allow_dev_auth:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Dev authentication is disabled. Sign in with Supabase Auth.",
        )

    existing = db.scalar(select(Profile).where(Profile.email == str(payload.email)))
    if existing is None:
        existing = Profile(
            id=str(uuid.uuid5(uuid.NAMESPACE_DNS, str(payload.email))),
            email=str(payload.email),
            display_name=payload.display_name.strip() or str(payload.email).split("@")[0],
            preferences={"explanation_style": "balanced", "cite_pages": True},
        )
        db.add(existing)
        db.commit()
        db.refresh(existing)

    token = create_dev_token(existing.id, existing.email, existing.display_name)
    return DevSessionResponse(
        access_token=token,
        profile=ProfileRead.model_validate(existing),
    )
