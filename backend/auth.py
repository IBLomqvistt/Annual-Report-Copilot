"""
Authentication module for Clerk JWT verification.

This module provides FastAPI dependencies for verifying Clerk authentication tokens.
Clerk tokens are JWTs signed with RS256 using JWKS (JSON Web Key Set).

Usage:
    from auth import get_current_user, require_auth

    @app.get("/protected")
    async def protected_route(user: dict = Depends(require_auth)):
        return {"user_id": user["user_id"]}

    @app.get("/optional-auth")
    async def optional_route(user: dict | None = Depends(get_current_user)):
        if user:
            return {"user_id": user["user_id"]}
        return {"message": "Anonymous user"}
"""

import os
import logging
from typing import Optional
from datetime import datetime, timezone

import jwt
import httpx
from fastapi import Header, HTTPException
from functools import lru_cache

logger = logging.getLogger(__name__)

# Clerk configuration
CLERK_SECRET_KEY = os.getenv("CLERK_SECRET_KEY", "")
CLERK_ISSUER = os.getenv("CLERK_ISSUER", "")  # e.g., "https://your-app.clerk.accounts.dev"

# Cache for JWKS keys (refresh every hour)
_jwks_cache: dict = {}
_jwks_cache_time: datetime | None = None
JWKS_CACHE_DURATION = 3600  # 1 hour


async def get_clerk_jwks() -> dict:
    """
    Fetch Clerk's JWKS (JSON Web Key Set) for token verification.
    Results are cached for 1 hour.
    """
    global _jwks_cache, _jwks_cache_time

    now = datetime.now(timezone.utc)

    # Return cached JWKS if still valid
    if _jwks_cache and _jwks_cache_time:
        age = (now - _jwks_cache_time).total_seconds()
        if age < JWKS_CACHE_DURATION:
            return _jwks_cache

    # Determine JWKS URL from issuer or construct from secret key
    if CLERK_ISSUER:
        jwks_url = f"{CLERK_ISSUER.rstrip('/')}/.well-known/jwks.json"
    else:
        # If no issuer configured, we can't fetch JWKS
        logger.warning("CLERK_ISSUER not configured, cannot fetch JWKS")
        return {}

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(jwks_url, timeout=10.0)
            response.raise_for_status()
            _jwks_cache = response.json()
            _jwks_cache_time = now
            logger.info(f"Fetched Clerk JWKS from {jwks_url}")
            return _jwks_cache
    except Exception as e:
        logger.error(f"Failed to fetch JWKS: {e}")
        # Return cached version if available, even if expired
        if _jwks_cache:
            return _jwks_cache
        return {}


def get_signing_key(jwks: dict, kid: str) -> Optional[dict]:
    """Get the signing key from JWKS by key ID (kid)."""
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            return key
    return None


async def verify_clerk_token(token: str) -> dict:
    """
    Verify a Clerk JWT token and return the payload.

    Args:
        token: The JWT token from the Authorization header

    Returns:
        dict: The decoded token payload with user_id, session_id, etc.

    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        # Decode header to get key ID (kid)
        unverified_header = jwt.get_unverified_header(token)
        kid = unverified_header.get("kid")

        if not kid:
            raise HTTPException(status_code=401, detail="Token missing key ID")

        # Get JWKS and find the signing key
        jwks = await get_clerk_jwks()
        signing_key = get_signing_key(jwks, kid)

        if not signing_key:
            # Try refreshing JWKS in case keys were rotated
            global _jwks_cache_time
            _jwks_cache_time = None
            jwks = await get_clerk_jwks()
            signing_key = get_signing_key(jwks, kid)

            if not signing_key:
                raise HTTPException(status_code=401, detail="Signing key not found")

        # Convert JWK to PEM for verification
        from jwt.algorithms import RSAAlgorithm
        public_key = RSAAlgorithm.from_jwk(signing_key)

        # Verify and decode the token
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            options={
                "verify_exp": True,
                "verify_aud": False,  # Clerk doesn't always set audience
                "verify_iss": bool(CLERK_ISSUER),
            },
            issuer=CLERK_ISSUER if CLERK_ISSUER else None,
        )

        return {
            "user_id": payload.get("sub"),
            "session_id": payload.get("sid"),
            "email": payload.get("email"),
            "name": payload.get("name"),
            "raw": payload,
        }

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError as e:
        logger.warning(f"Invalid token: {e}")
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Token verification error: {e}")
        raise HTTPException(status_code=401, detail="Authentication failed")


async def get_current_user(authorization: str = Header(default="")) -> Optional[dict]:
    """
    FastAPI dependency that extracts and verifies the user from the Authorization header.

    Returns None if no token is provided (allows unauthenticated access).
    Use this for endpoints that should work for both authenticated and anonymous users.

    Args:
        authorization: The Authorization header value (e.g., "Bearer <token>")

    Returns:
        dict: User info with user_id, session_id, email, etc., or None if not authenticated
    """
    # No auth header provided
    if not authorization:
        return None

    # Check for Bearer token format
    if not authorization.startswith("Bearer "):
        return None

    token = authorization.split(" ", 1)[1]
    if not token:
        return None

    # Skip verification if Clerk is not configured
    if not CLERK_ISSUER:
        logger.debug("Clerk not configured, skipping token verification")
        return None

    try:
        return await verify_clerk_token(token)
    except HTTPException:
        # For optional auth, return None instead of raising
        return None


async def require_auth(authorization: str = Header(...)) -> dict:
    """
    FastAPI dependency that REQUIRES authentication.

    Use this for endpoints that should only be accessible to authenticated users.
    Raises 401 if no valid token is provided.

    Args:
        authorization: The Authorization header value (required)

    Returns:
        dict: User info with user_id, session_id, email, etc.

    Raises:
        HTTPException: 401 if authentication fails
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="Authorization header required")

    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")

    token = authorization.split(" ", 1)[1]
    if not token:
        raise HTTPException(status_code=401, detail="Token required")

    # If Clerk is not configured, reject the request
    if not CLERK_ISSUER:
        raise HTTPException(
            status_code=500,
            detail="Authentication not configured. Set CLERK_ISSUER environment variable."
        )

    return await verify_clerk_token(token)


def get_user_namespace(user: Optional[dict]) -> str:
    """
    Get the namespace for a user's data (for Pinecone isolation).

    Args:
        user: User dict from get_current_user/require_auth, or None for anonymous

    Returns:
        str: "chainiq" namespace where all shared documents are stored
    """
    # For now, ALL users (authenticated or not) share the "chainiq" namespace
    # This contains the demo SEC filings (PLTR, SNOW, DDOG, MDB, CRWD)
    # TODO: Implement per-user namespaces when users can upload their own documents
    namespace = "chainiq"
    print(f"[AUTH DEBUG] get_user_namespace() returning: '{namespace}' for user: {user}")
    return namespace
