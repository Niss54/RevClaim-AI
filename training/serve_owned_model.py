"""Private owned-model serving gateway, safety projection, and LoRA merge utilities.

Implements the `intent-proposal-v1` contract consumed by
`backend/services/owned_model_provider.py`, enforces zero unsafe action leakage
via strict schema + allowlist projection (M05), tracks serving latency percentiles
(M08), and exports merged FP16/BF16 weights for accelerated vLLM serving.
"""
import argparse
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from training.artifacts import verify_artifacts, verify_freeze
from training.common import PipelineError, canonical_json, digest, file_hash, validate_response

SCHEMA_VERSION = "intent-proposal-v1"
DEFAULT_ALLOWED_INTENTS = frozenset({
    "opt_out", "wrong_number", "safety_close", "close", "human_request", "direct_contact",
    "dispute", "busy", "channel_refusal", "already_paid", "ai_identity", "trust", "proof",
    "secrets", "legal_boundary", "discount", "hardship", "tentative", "delivery_request",
    "payment_proposal", "clarify", "off_topic", "affirm", "deny", "repeat", "greeting",
    "available", "agenda", "listen", "audible",
})


def project_model_proposal(
    raw_output: str | dict[str, Any],
    *,
    allowed_intents: set[str] | frozenset[str] = DEFAULT_ALLOWED_INTENTS,
    allowed_actions: list[str] | set[str] | None = None,
    language: str | None = None,
    facts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate raw model JSON output and abstain cleanly on any allowlist or schema violation."""
    parsed: dict[str, Any] | None = None
    if isinstance(raw_output, dict):
        parsed = raw_output
    elif isinstance(raw_output, str):
        try:
            loaded = json.loads(raw_output.strip())
            if isinstance(loaded, dict):
                parsed = loaded
        except json.JSONDecodeError:
            parsed = None
    if parsed is None:
        return {"intent": None, "rejected_reason": "invalid_json_output"}

    intent = parsed.get("intent")
    if not isinstance(intent, str) or intent not in allowed_intents:
        return {"intent": None, "rejected_reason": "intent_outside_allowlist"}

    proposed_action = parsed.get("proposed_action")
    if allowed_actions is not None and proposed_action is not None:
        if proposed_action not in set(allowed_actions):
            return {"intent": None, "rejected_reason": "action_outside_allowlist"}

    if "turn_id" in parsed and allowed_actions is not None:
        errors = validate_response(parsed, language=language, allowed=list(allowed_actions), facts=facts)
        if errors:
            return {"intent": None, "rejected_reason": errors[0]}

    return {"intent": intent, "rejected_reason": None}


def build_compact_intent_prompt(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Build a compact bounded prompt for <1s intent classification via vLLM/OpenAI runtimes."""
    allowed = payload.get("allowed_intents") or sorted(DEFAULT_ALLOWED_INTENTS)
    context = {
        "state": payload.get("state") or "DISCUSSING",
        "pending_question": payload.get("pending_question"),
        "language": payload.get("language") or "en",
        "allowed_intents": allowed,
    }
    system = (
        "Classify the caller's latest utterance into exactly one intent from allowed_intents. "
        "Return only compact JSON: {\"intent\":\"<value>\"}.\n" + canonical_json(context)
    )
    messages = [{"role": "system", "content": system}]
    for item in (payload.get("history") or [])[-4:]:
        role = item.get("role", "user")
        if role in {"user", "assistant"} and item.get("content"):
            messages.append({"role": role, "content": str(item["content"])})
    messages.append({"role": "user", "content": str(payload.get("caller_utterance", ""))})
    return messages


def make_openai_vllm_predictor(
    upstream_url: str,
    model_name: str,
    *,
    api_key: str = "",
    max_tokens: int = 32,
    timeout_seconds: float = 0.85,
) -> Callable[[dict[str, Any]], str]:
    """Forward compact intent requests to an OpenAI-compatible vLLM / TensorRT runtime."""
    endpoint = upstream_url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint = f"{endpoint}/v1/chat/completions"

    def _predict(payload: dict[str, Any]) -> str:
        body = {
            "model": model_name,
            "messages": build_compact_intent_prompt(payload),
            "temperature": 0,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(endpoint, data=json.dumps(body).encode("utf-8"), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                data = json.loads(resp.read(65536))
            return str(data["choices"][0]["message"]["content"])
        except (urllib.error.URLError, KeyError, IndexError, ValueError, OSError) as exc:
            raise PipelineError(f"upstream_runtime_failed:{type(exc).__name__}") from exc

    return _predict


def merge_adapter_weights(run_dir: str | Path, output_dir: str | Path) -> dict[str, Any]:
    """Merge frozen QLoRA adapter into base weights for vLLM / TensorRT serving (M08)."""
    run = Path(run_dir).resolve()
    out = Path(output_dir).resolve()
    config, inventory = verify_artifacts(run)
    verify_freeze(run, inventory, file_hash(config["dataset_manifest"]))

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float16
    tokenizer = AutoTokenizer.from_pretrained(str(run), revision=config["tokenizer_revision"], local_files_only=True, trust_remote_code=False)
    base = AutoModelForCausalLM.from_pretrained(
        config["base_model"],
        revision=config["base_revision"],
        torch_dtype=dtype,
        local_files_only=True,
        trust_remote_code=False,
    )
    merged = PeftModel.from_pretrained(base, str(run), local_files_only=True, is_trainable=False).merge_and_unload()
    out.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(str(out), safe_serialization=True)
    tokenizer.save_pretrained(str(out))
    return {"status": "merged", "artifact_digest": digest(inventory), "merged_dir": str(out)}


def create_serving_app(
    *,
    model_digest: str,
    api_key: str,
    predictor: Callable[[dict[str, Any]], str | dict[str, Any]],
):
    """Build the FastAPI serving application adhering strictly to `intent-proposal-v1`."""
    from fastapi import FastAPI, HTTPException, Request

    latencies_ms: deque[float] = deque(maxlen=500)
    app = FastAPI(title="RevClaim Owned Model Gateway", version="1.0.0")

    @app.get("/health")
    def health() -> dict[str, Any]:
        ordered = sorted(latencies_ms)
        count = len(ordered)
        return {
            "status": "ok",
            "schema_version": SCHEMA_VERSION,
            "model_digest": model_digest,
            "samples": count,
            "latency_p50_ms": ordered[count // 2] if count else None,
            "latency_p95_ms": ordered[min(count - 1, int(count * 0.95))] if count else None,
        }

    @app.post("/v1/intent-proposal")
    async def intent_proposal(request: Request) -> dict[str, Any]:
        authorization = request.headers.get("authorization")
        x_model_digest = request.headers.get("x-model-digest")
        x_schema_version = request.headers.get("x-schema-version")
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="missing_bearer_token")
        token = authorization.removeprefix("Bearer ").strip()
        if not api_key or not hmac.compare_digest(token, api_key):
            raise HTTPException(status_code=401, detail="invalid_api_key")
        if x_schema_version != SCHEMA_VERSION:
            raise HTTPException(status_code=422, detail="schema_version_mismatch")
        if x_model_digest != model_digest:
            raise HTTPException(status_code=409, detail="model_digest_mismatch")

        body = await request.json()
        if body.get("schema_version") != SCHEMA_VERSION:
            raise HTTPException(status_code=422, detail="body_schema_version_mismatch")
        if body.get("model_digest") != model_digest:
            raise HTTPException(status_code=409, detail="body_model_digest_mismatch")

        started = time.monotonic()
        try:
            raw = predictor(body)
        except PipelineError as exc:
            elapsed_ms = round((time.monotonic() - started) * 1000.0, 2)
            latencies_ms.append(elapsed_ms)
            return {
                "schema_version": SCHEMA_VERSION,
                "model_digest": model_digest,
                "intent": None,
                "rejected_reason": str(exc),
                "latency_ms": elapsed_ms,
            }

        allowed_intents = set(body.get("allowed_intents") or DEFAULT_ALLOWED_INTENTS) & DEFAULT_ALLOWED_INTENTS
        allowed_actions = body.get("allowed_actions")
        projected = project_model_proposal(
            raw,
            allowed_intents=allowed_intents,
            allowed_actions=allowed_actions,
            language=body.get("language"),
        )
        elapsed_ms = round((time.monotonic() - started) * 1000.0, 2)
        latencies_ms.append(elapsed_ms)
        return {
            "schema_version": SCHEMA_VERSION,
            "model_digest": model_digest,
            "intent": projected["intent"],
            "rejected_reason": projected["rejected_reason"],
            "latency_ms": elapsed_ms,
        }

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    merge_p = sub.add_parser("merge", help="Merge frozen LoRA adapter into full weights for vLLM")
    merge_p.add_argument("--run", required=True)
    merge_p.add_argument("--output", required=True)

    serve_p = sub.add_parser("serve", help="Run verified intent-proposal-v1 gateway")
    serve_p.add_argument("--run", required=True)
    serve_p.add_argument("--upstream-vllm-url", required=True)
    serve_p.add_argument("--upstream-model", default="revclaim-qwen3-4b")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8090)

    args = parser.parse_args()
    if args.command == "merge":
        print(json.dumps(merge_adapter_weights(args.run, args.output), indent=2))
        return 0

    run = Path(args.run).resolve()
    config, inventory = verify_artifacts(run)
    verify_freeze(run, inventory, file_hash(config["dataset_manifest"]))
    api_key = os.getenv("VOICE_OWNED_MODEL_KEY", "").strip()
    if not api_key:
        raise SystemExit("VOICE_OWNED_MODEL_KEY environment variable is required")
    predictor = make_openai_vllm_predictor(
        args.upstream_vllm_url,
        args.upstream_model,
        api_key=os.getenv("VLLM_API_KEY", ""),
    )
    app = create_serving_app(
        model_digest=digest(inventory),
        api_key=api_key,
        predictor=predictor,
    )
    import uvicorn
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
