from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

import jwt
from fastapi import HTTPException, status

from app.config import Settings

DEV_SECRET = "mnemos-local-dev-jwt-secret-change-in-production"


@dataclass
class AuthUser:
    user_id: str
    email: str
    display_name: str


@lru_cache(maxsize=4)
def _get_jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(jwks_url, cache_keys=True)


def create_dev_token(user_id: str, email: str, display_name: str = "") -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "user_metadata": {"display_name": display_name or email.split("@")[0]},
        "iss": "mnemos-dev",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
    }
    return jwt.encode(payload, DEV_SECRET, algorithm="HS256")


def verify_bearer_token(token: str, settings: Settings) -> AuthUser:
    """
    Verify Supabase JWT using:
      1. Supabase JWKS endpoint (ES256 / RS256 asymmetric keys — Supabase standard)
      2. Supabase legacy HS256 JWT secret (when configured)
      3. Local dev JWT (only when ALLOW_DEV_AUTH=true)
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    # 1. Supabase JWKS (preferred for asymmetric ES256/RS256 tokens)
    jwks_url = settings.resolved_jwks_url
    if jwks_url:
        try:
            header = jwt.get_unverified_header(token)
            alg = header.get("alg", "")
            if alg in {"ES256", "RS256"}:
                jwks_client = _get_jwks_client(jwks_url)
                signing_key = jwks_client.get_signing_key_from_jwt(token)
                payload = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["ES256", "RS256"],
                    options={"verify_aud": False},
                )
                return _extract_auth_user(payload)
        except Exception:
            if not settings.allow_dev_auth and not settings.supabase_jwt_secret:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired Supabase token.",
                )

    # 2. Supabase legacy HS256 JWT secret (if configured)
    if settings.supabase_jwt_secret:
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
            return _extract_auth_user(payload)
        except jwt.PyJWTError:
            if not settings.allow_dev_auth:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired authentication token.",
                )

    # 3. Local dev auth token (only permitted when allow_dev_auth=True)
    if settings.allow_dev_auth:
        try:
            payload = jwt.decode(
                token,
                DEV_SECRET,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
            return _extract_auth_user(payload)
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication provider is not configured.",
    )


def _extract_auth_user(payload: dict) -> AuthUser:
    sub: Optional[str] = payload.get("sub")
    email: Optional[str] = payload.get("email")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim.",
        )
    metadata = payload.get("user_metadata") or {}
    resolved_email = email or f"{sub}@mnemos.local"
    display_name = metadata.get("display_name") or metadata.get("full_name") or resolved_email.split("@")[0]
    return AuthUser(user_id=sub, email=resolved_email, display_name=display_name)
