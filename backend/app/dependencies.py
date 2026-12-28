from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models.entities import Profile
from app.utils.security import AuthUser, verify_bearer_token


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Profile:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header with Bearer token is required.",
        )

    token = authorization.split(" ", 1)[1].strip()
    auth_user: AuthUser = verify_bearer_token(token, settings)

    profile = db.get(Profile, auth_user.user_id)
    if profile is None:
        profile = Profile(
            id=auth_user.user_id,
            email=auth_user.email,
            display_name=auth_user.display_name,
            preferences={"explanation_style": "balanced", "cite_pages": True},
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)

    return profile
