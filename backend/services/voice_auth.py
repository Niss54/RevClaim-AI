"""Tenant-scoped operator and service authentication for the voice API."""

import json
import os
import secrets

import httpx
from fastapi import HTTPException

try:
    import jwt
    from jwt import PyJWKClient
except ImportError:
    jwt = None
    PyJWKClient = None

try:
    import psycopg
except ImportError:
    psycopg = None

_JWKS_CLIENTS: dict[str, "PyJWKClient"] = {}


def _get_jwks_client(jwks_url: str):
    client = _JWKS_CLIENTS.get(jwks_url)
    if client is None and PyJWKClient is not None:
        client = PyJWKClient(jwks_url, timeout=5)
        _JWKS_CLIENTS[jwks_url] = client
    return client


def _lookup_neon_tenant(user_id: str) -> str:
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn or psycopg is None:
        return ""
    try:
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT org_id::text FROM public.profiles WHERE id = %s::uuid LIMIT 1",
                    (user_id,),
                )
                row = cur.fetchone()
                return str(row[0]) if row and row[0] else ""
    except Exception:
        return ""


def _resolve_verified_tenant(user_id: str) -> str:
    if not isinstance(user_id, str) or not user_id:
        raise HTTPException(401, "Invalid voice access token")
    try:
        tenants = json.loads(os.getenv("VOICE_USER_TENANTS", "{}"))
    except json.JSONDecodeError:
        tenants = {}
    # Server-managed mapping or database membership, never user_metadata or a browser header.
    tenant_id = tenants.get(user_id) if isinstance(tenants, dict) else ""
    if not tenant_id:
        tenant_id = _lookup_neon_tenant(user_id)
    if not isinstance(tenant_id, str) or not tenant_id:
        raise HTTPException(403, "No voice tenant membership")
    return tenant_id


def resolve_tenant(authorization=None, x_voice_internal_key=None, x_voice_tenant_id=None):
    if x_voice_internal_key is not None:
        expected = os.getenv("VOICE_INTERNAL_API_KEY", "")
        if not expected or not secrets.compare_digest(x_voice_internal_key, expected):
            raise HTTPException(401, "Invalid internal voice key")
        tenant = (x_voice_tenant_id or "").strip()
        if not tenant:
            raise HTTPException(503, "Internal voice tenant is not configured")
        return tenant

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Voice authentication required")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(401, "Voice authentication required")

    jwks_url = (os.getenv("NEON_AUTH_JWKS_URL") or os.getenv("VOICE_JWKS_URL") or "").strip()
    neon_base = os.getenv("NEON_AUTH_BASE_URL", "").rstrip("/")
    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    supabase_key = os.getenv("SUPABASE_ANON_KEY", "")

    # 1. Verify Neon Auth EdDSA/RS256 JWT when token is a JWT and JWKS is configured.
    if jwks_url and token.count(".") == 2 and jwt is not None:
        try:
            client = _get_jwks_client(jwks_url)
            signing_key = client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["EdDSA", "RS256", "ES256"],
                leeway=60,
                options={"verify_aud": False},
            )
            return _resolve_verified_tenant(payload.get("sub", ""))
        except HTTPException:
            raise
        except jwt.PyJWTError:
            raise HTTPException(401, "Invalid voice access token") from None
        except Exception:
            raise HTTPException(503, "Voice identity verification unavailable") from None

    # 2. Verify Supabase token when configured (preserves legacy Supabase auth compatibility).
    if supabase_url and supabase_key:
        try:
            response = httpx.get(
                f"{supabase_url}/auth/v1/user",
                headers={"Authorization": authorization, "apikey": supabase_key},
                timeout=5,
            )
            if response.status_code != 200:
                raise HTTPException(401, "Invalid voice access token")
            user_id = response.json().get("id")
        except HTTPException:
            raise
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, "Voice identity verification unavailable") from None
        return _resolve_verified_tenant(user_id)

    # 3. Verify Neon Auth session bearer token when no Supabase identity provider is configured.
    if neon_base:
        try:
            response = httpx.get(
                f"{neon_base}/get-session",
                headers={"Authorization": authorization},
                timeout=5,
            )
            if response.status_code != 200:
                raise HTTPException(401, "Invalid voice access token")
            data = response.json() or {}
            user_id = (data.get("user") or {}).get("id")
        except HTTPException:
            raise
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, "Voice identity verification unavailable") from None
        return _resolve_verified_tenant(user_id)

    raise HTTPException(503, "Voice identity provider is not configured")


def resolve_internal_service(x_voice_internal_key=None, x_voice_tenant_id=None):
    expected = os.getenv("VOICE_INTERNAL_API_KEY", "")
    if not expected:
        raise HTTPException(503, "Internal voice service key is not configured")
    if not x_voice_internal_key or not secrets.compare_digest(x_voice_internal_key, expected):
        raise HTTPException(401, "Invalid internal voice key")
    tenant = (x_voice_tenant_id or "").strip()
    if not tenant:
        raise HTTPException(403, "Internal voice tenant is required")
    return tenant
