"""Unit tests for Neon Auth EdDSA JWT verification and NeonVoiceRepository boundaries."""

import json
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519
from fastapi import HTTPException

from backend.contracts.voice import VoiceError
from backend.services import voice_auth
from backend.services.voice_ledger import NeonVoiceRepository


def test_resolve_tenant_verifies_neon_eddsa_jwt_and_rejects_tampered_tokens(monkeypatch):
    private_key = ed25519.Ed25519PrivateKey.generate()
    public_key = private_key.public_key()
    user_id = "11111111-1111-4111-8111-111111111111"

    token = jwt.encode(
        {"sub": user_id, "email": "owner@revclaim.test", "exp": int(time.time()) + 300},
        private_key,
        algorithm="EdDSA",
        headers={"kid": "test-ed25519"},
    )

    class FakeJwkClient:
        def get_signing_key_from_jwt(self, _jwt):
            return SimpleNamespace(key=public_key)

    monkeypatch.setenv("NEON_AUTH_JWKS_URL", "https://example.neonauth.test/.well-known/jwks.json")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.setenv("VOICE_USER_TENANTS", json.dumps({user_id: "org_neon_1"}))
    monkeypatch.setattr(voice_auth, "_get_jwks_client", lambda _url: FakeJwkClient())

    assert voice_auth.resolve_tenant(authorization=f"Bearer {token}") == "org_neon_1"

    other_key = ed25519.Ed25519PrivateKey.generate()
    forged = jwt.encode(
        {"sub": user_id, "exp": int(time.time()) + 300},
        other_key,
        algorithm="EdDSA",
        headers={"kid": "test-ed25519"},
    )
    with pytest.raises(HTTPException) as exc:
        voice_auth.resolve_tenant(authorization=f"Bearer {forged}")
    assert exc.value.status_code == 401


def test_resolve_tenant_queries_neon_profiles_and_denies_missing_membership(monkeypatch):
    private_key = ed25519.Ed25519PrivateKey.generate()
    public_key = private_key.public_key()
    user_id = "22222222-2222-4222-8222-222222222222"

    token = jwt.encode(
        {"sub": user_id, "exp": int(time.time()) + 300},
        private_key,
        algorithm="EdDSA",
    )

    monkeypatch.setenv("NEON_AUTH_JWKS_URL", "https://example.neonauth.test/.well-known/jwks.json")
    monkeypatch.delenv("VOICE_USER_TENANTS", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.setattr(
        voice_auth,
        "_get_jwks_client",
        lambda _url: SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=public_key)),
    )
    monkeypatch.setattr(voice_auth, "_lookup_neon_tenant", lambda uid: "org-from-db" if uid == user_id else "")

    assert voice_auth.resolve_tenant(authorization=f"Bearer {token}") == "org-from-db"

    monkeypatch.setattr(voice_auth, "_lookup_neon_tenant", lambda _uid: "")
    with pytest.raises(HTTPException) as exc:
        voice_auth.resolve_tenant(authorization=f"Bearer {token}")
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_neon_voice_repository_rejects_non_uuid_identifiers():
    repo = NeonVoiceRepository(":memory:")
    with pytest.raises(VoiceError) as exc:
        await repo.resolve_contact_id("not-a-uuid", "11111111-1111-4111-8111-111111111111")
    assert exc.value.code == "not_found"
