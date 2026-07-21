from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.db.session import get_conn
from app.settings import settings

security = HTTPBearer()

# Thread-safe in-memory JWKS cache (refreshes every 10 minutes)
_jwks_cache: dict[str, Any] = {}
_jwks_fetched_at: float = 0
_JWKS_TTL = 600  # seconds
_jwks_lock: asyncio.Lock | None = None


def _get_jwks_lock() -> asyncio.Lock:
    global _jwks_lock
    if _jwks_lock is None:
        _jwks_lock = asyncio.Lock()
    return _jwks_lock


async def _get_jwks() -> dict:
    global _jwks_cache, _jwks_fetched_at
    async with _get_jwks_lock():
        if _jwks_cache and (time.time() - _jwks_fetched_at) < _JWKS_TTL:
            return _jwks_cache
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"{settings.kinde_issuer_url}/.well-known/jwks.json",
                timeout=5,
            )
            r.raise_for_status()
        _jwks_cache = r.json()
        _jwks_fetched_at = time.time()
        return _jwks_cache


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(security),
) -> dict:
    token = credentials.credentials
    try:
        header = jwt.get_unverified_header(token)
        jwks = await _get_jwks()
        key = next((k for k in jwks["keys"] if k.get("kid") == header.get("kid")), None)
        if not key:
            raise HTTPException(status_code=401, detail="Token key not found")
        payload = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            # Audience: Kinde tokens use the API URL as audience — set KINDE_AUDIENCE in env
            # or leave as None to accept any audience from this issuer.
            audience=settings.kinde_audience or None,
            options={"verify_aud": settings.kinde_audience != ""},
        )
        # Validate issuer
        if payload.get("iss") != settings.kinde_issuer_url:
            raise HTTPException(status_code=401, detail="Invalid token issuer")
        return payload
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc


def get_user_business_id(
    user: dict = Depends(get_current_user),
) -> str:
    """
    Returns the business_id for the authenticated Kinde user.
    Raises 404 if the user has no business yet.
    """
    kinde_sub = user.get("sub")
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM businesses WHERE kinde_user_id = %s",
                (kinde_sub,),
            )
            row = cur.fetchone()
    if not row:
        raise HTTPException(
            status_code=404,
            detail="No business associated with this account. Contact support.",
        )
    return str(row[0])
