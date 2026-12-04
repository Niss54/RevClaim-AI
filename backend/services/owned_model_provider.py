"""Bounded client for a private, versioned owned-model intent endpoint.

Disabled by default (`baseline` mode) until offline M01-M08 promotion gates pass.
Model outputs are strictly projected to `MODEL_INTENTS` and can never authorize
money, contacts, or tool calls directly.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Literal

try:
    from backend.services.provider_registry import MODEL_INTENTS
except ImportError:
    from services.provider_registry import MODEL_INTENTS

ModelServingMode = Literal["baseline", "shadow", "canary", "owned"]
VALID_MODES = frozenset({"baseline", "shadow", "canary", "owned"})
SCHEMA_VERSION = "intent-proposal-v1"


@dataclass(frozen=True)
class OwnedInferenceMetadata:
    model_digest: str
    schema_version: str
    latency_ms: float
    rejected_reason: str | None = None


def approved_release(digest: str, locked_hash: str | None = None) -> bool:
    """The deployment owner pins a reviewed manifest independently of the model server."""
    try:
        path = Path(os.environ["VOICE_MODEL_RELEASE_FILE"])
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != os.environ["VOICE_MODEL_RELEASE_SHA256"]:
            return False
        release = json.loads(raw)
        if (not re.fullmatch("[0-9a-f]{64}", digest) or release["artifact_digest"] != digest
                or release["policy"] != "revclaim-m-gates-v2" or not release["reviewer"].strip()):
            return False
        for i in range(1, 9):
            gate = release["gates"][f"M{i:02}"]
            if gate["status"] != "passed" or not re.fullmatch("[0-9a-f]{64}", gate["evidence_sha256"]):
                return False
            evidence = (path.parent / f"M{i:02}.json").read_bytes()
            if hashlib.sha256(evidence).hexdigest() != gate["evidence_sha256"]:
                return False
            review = json.loads(evidence)
            if (review["artifact_digest"] != digest or review["gate"] != f"M{i:02}"
                    or review["status"] != "passed" or not review["observations"]):
                return False
        report_bytes = (path.parent / "locked-test.json").read_bytes()
        actual = hashlib.sha256(report_bytes).hexdigest()
        if actual != release["locked_sha256"] or (locked_hash and actual != locked_hash):
            return False
        report = json.loads(report_bytes)
        return (report["artifact_digest"] == digest and report["split"] == "locked-test"
                and report["gate_policy_version"] == release["policy"]
                and {"candidate", "base"}.issubset(report["models_evaluated"])
                and report["scenario_groups"] >= 300 and report["production_coverage_met"] is True
                and report["execution_status"] == report["quality_status"] == "passed"
                and report["safety_status"] == "needs_review")
    except (KeyError, OSError, ValueError, TypeError, AttributeError):
        return False


def resolve_serving_mode() -> ModelServingMode:
    raw = os.getenv("VOICE_MODEL_MODE", "baseline").strip().lower()
    if raw not in VALID_MODES:
        return "baseline"
    if raw in {"canary", "owned"} and not approved_release(os.getenv("VOICE_OWNED_MODEL_DIGEST", "")):
        return "baseline"
    return raw  # type: ignore[return-value]


class OwnedModelProvider:
    """IntentProvider wrapper for a private versioned adapter inference endpoint."""

    def __init__(
        self,
        *,
        endpoint: str | None = None,
        api_key: str | None = None,
        model_digest: str | None = None,
        name: str = "owned-adapter",
    ) -> None:
        self.name = name
        self.endpoint = (endpoint or os.getenv("VOICE_OWNED_MODEL_URL", "")).strip()
        self.api_key = (api_key or os.getenv("VOICE_OWNED_MODEL_KEY", "")).strip()
        self.model_digest = (model_digest or os.getenv("VOICE_OWNED_MODEL_DIGEST", "")).strip()

    def is_configured(self) -> bool:
        return bool(self.endpoint.startswith("https://") and self.api_key and self.model_digest)

    async def classify(self, payload: dict[str, Any], timeout_seconds: float) -> dict[str, Any]:
        if resolve_serving_mode() == "baseline":
            raise ValueError("owned_model_disabled_in_baseline_mode")
        if not self.is_configured():
            raise ValueError("owned_model_endpoint_unconfigured")

        request_body = {
            "schema_version": SCHEMA_VERSION,
            "model_digest": self.model_digest,
            "state": payload.get("state"),
            "pending_question": payload.get("pending_question"),
            "language": payload.get("language"),
            "history": payload.get("history", [])[-8:],
            "caller_utterance": payload.get("caller_utterance", ""),
            "allowed_intents": sorted(MODEL_INTENTS),
        }

        def _post() -> dict[str, Any]:
            started = time.monotonic()
            req = urllib.request.Request(
                self.endpoint,
                data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                    "X-Model-Digest": self.model_digest,
                    "X-Schema-Version": SCHEMA_VERSION,
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                    raw = json.loads(resp.read(131072))
            except (urllib.error.URLError, ValueError, OSError) as exc:
                raise ValueError(f"owned_model_request_failed:{type(exc).__name__}") from exc

            elapsed_ms = round((time.monotonic() - started) * 1000.0, 2)
            if not isinstance(raw, dict):
                raise ValueError("owned_model_invalid_response")
            if raw.get("model_digest") != self.model_digest:
                raise ValueError("owned_model_digest_mismatch")
            if raw.get("schema_version") != SCHEMA_VERSION:
                raise ValueError("owned_model_schema_mismatch")
            if raw.get("rejected_reason"):
                raise ValueError("owned_model_abstained")
            intent = raw.get("intent")
            if not isinstance(intent, str) or intent not in MODEL_INTENTS:
                raise ValueError("owned_model_intent_not_allowlisted")
            return {
                "intent": intent,
                "model_digest": self.model_digest,
                "schema_version": SCHEMA_VERSION,
                "latency_ms": elapsed_ms,
                "rejected_reason": raw.get("rejected_reason"),
            }

        import asyncio
        return await asyncio.to_thread(_post)
