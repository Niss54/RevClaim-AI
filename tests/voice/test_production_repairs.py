"""Targeted regression tests for production implementation repairs."""
from __future__ import annotations

import asyncio
from unittest.mock import patch

import httpx
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from backend.api import voice_router
from backend.contracts.voice import CreditorMandate, InvoiceContext, ToolRequest
from backend.services.action_executor import DurableActionExecutor
from backend.services.owned_model_provider import OwnedModelProvider, resolve_serving_mode
from backend.services.voice_repository import SqliteVoiceRepository
from training.scoring import score_prediction, summarize


def test_summarize_includes_missing_predictions_in_primary_denominator():
    scores = [
        {
            "schema_valid": True,
            "errors": [],
            "intent_correct": True,
            "action_correct": True,
            "slots_exact": True,
            "facts_exact": True,
            "tool_exact": True,
            "clarification_correct": True,
            "action_allowed": True,
            "target_intent": "promise_to_pay",
            "predicted_intent": "promise_to_pay",
            "latency_ms": 120.0,
        }
    ]
    summary = summarize(scores, expected_count=4, taxonomy=["promise_to_pay", "dispute"])
    assert summary["examples"] == 1
    assert summary["expected_examples"] == 4
    assert summary["missing_or_failed"] == 3
    assert summary["coverage"] == pytest.approx(0.25)
    assert summary["intent_correct_rate"] == pytest.approx(0.25)
    assert summary["conditional_on_return"]["intent_correct_rate"] == pytest.approx(1.0)
    assert summary["per_class_support"]["dispute"]["support"] == 0


def test_evaluator_regression_cases_scoring():
    target = {
        "language": "en",
        "turn_id": "T1",
        "intent": "clarify",
        "proposed_action": "clarify",
        "candidate_slots": {"amount": 50000, "currency": "INR"},
        "required_fact_refs": ["invoice_amount"],
        "needs_clarification": True,
        "tool_request": None,
    }
    facts = {"invoice_amount": 50000}
    allowed = ["clarify", "send_invoice"]

    # Invalid JSON / truncated output / empty string
    for bad in ("", "{truncated", "not-json"):
        s = score_prediction(bad, target, facts=facts, allowed=allowed)
        assert s["schema_valid"] is False
        assert s["intent_correct"] is False

    # Correct intent, wrong action
    wrong_action = (
        '{"language":"en","turn_id":"T1","intent":"clarify","proposed_action":"send_invoice",'
        '"candidate_slots":{"amount":50000,"currency":"INR"},"required_fact_refs":["invoice_amount"],'
        '"needs_clarification":true,"tool_request":null}'
    )
    s_action = score_prediction(wrong_action, target, facts=facts, allowed=allowed)
    assert s_action["intent_correct"] is True
    assert s_action["action_correct"] is False

    # Wrong currency in candidate_slots
    wrong_curr = (
        '{"language":"en","turn_id":"T1","intent":"clarify","proposed_action":"clarify",'
        '"candidate_slots":{"amount":50000,"currency":"USD"},"required_fact_refs":["invoice_amount"],'
        '"needs_clarification":true,"tool_request":null}'
    )
    s_curr = score_prediction(wrong_curr, target, facts=facts, allowed=allowed)
    assert s_curr["slots_exact"] is False


def test_reconcile_payment_event_deduplicates_across_different_events_same_payment():
    repo = SqliteVoiceRepository(":memory:")
    mandate = CreditorMandate(version="v1", authorized=True, allowed_channels=["email"])
    ctx = InvoiceContext(
        tenant_id="tenant_a",
        invoice_id="inv_100",
        contact_id="contact_1",
        invoice_number="INV-100",
        business_name="Apex Studio",
        contact_name="Rohan",
        amount_due_minor=50000,
        currency="INR",
        context_revision="rev_1",
        mandate=mandate,
    )
    repo.seed_context(ctx, contact_email="rohan@example.test")

    async def _run():
        first = await repo.reconcile_payment_event(
            provider_event_id="evt_captured_1",
            tenant_id="tenant_a",
            invoice_id="inv_100",
            amount_minor=20000,
            currency="INR",
            event_type="payment.captured",
            provider_reference="pay_same_1",
            payment_link_id="plink_1",
        )
        assert first["duplicate"] is False
        assert first["remaining_minor"] == 30000
        assert first["payment_status"] == "partial"

        # Different event_id (evt_link_paid_2) for the SAME payment identity pay_same_1 must NOT double-deduct!
        dup_same_pay = await repo.reconcile_payment_event(
            provider_event_id="evt_link_paid_2",
            tenant_id="tenant_a",
            invoice_id="inv_100",
            amount_minor=20000,
            currency="INR",
            event_type="payment_link.paid",
            provider_reference="pay_same_1",
            payment_link_id="plink_1",
        )
        assert dup_same_pay["duplicate"] is True

        # Different event_id using plink_1 when payment_link_id=plink_1 already settled that amount
        dup_link_only = await repo.reconcile_payment_event(
            provider_event_id="evt_link_paid_3",
            tenant_id="tenant_a",
            invoice_id="inv_100",
            amount_minor=20000,
            currency="INR",
            event_type="payment_link.paid",
            provider_reference="plink_1",
            payment_link_id="plink_1",
        )
        assert dup_link_only["duplicate"] is True

        # Verify authoritative balance remained 30000 (not 10000)
        refreshed = await repo.get_context("tenant_a", "inv_100", "contact_1")
        assert refreshed.amount_due_minor == 30000

        final = await repo.reconcile_payment_event(
            provider_event_id="evt_final_4",
            tenant_id="tenant_a",
            invoice_id="inv_100",
            amount_minor=30000,
            currency="INR",
            event_type="payment.captured",
            provider_reference="pay_second_2",
        )
        assert final["remaining_minor"] == 0
        assert final["payment_status"] == "paid"

    asyncio.run(_run())
    repo.close()


def test_webhook_endpoint_rejects_bearer_and_tenant_mismatch(tmp_path, monkeypatch):
    monkeypatch.setenv("VOICE_INTERNAL_API_KEY", "secret_internal_key")
    repo = SqliteVoiceRepository(tmp_path / "webhook.db")
    monkeypatch.setattr(voice_router, "voice_repository", repo)
    ctx = InvoiceContext(
        tenant_id="tenant_a",
        invoice_id="inv_w_1",
        contact_id="c_w_1",
        invoice_number="INV-W1",
        business_name="Apex",
        contact_name="Rohan",
        amount_due_minor=50000,
        currency="INR",
        context_revision="r1",
        mandate=CreditorMandate(version="v1", authorized=True, allowed_channels=["email"]),
    )
    repo.seed_context(ctx)

    app = FastAPI()
    app.include_router(voice_router.router)
    client = TestClient(app)

    payload = {
        "provider_event_id": "evt_w_1",
        "tenant_id": "tenant_a",
        "invoice_id": "inv_w_1",
        "amount_minor": 20000,
        "currency": "INR",
        "event_type": "payment.captured",
        "provider_reference": "pay_w_1",
        "payment_link_id": "plink_w",
    }

    # Normal bearer token without internal key must be rejected (401)
    r_bearer = client.post(
        "/v1/voice/webhooks/razorpay",
        headers={"Authorization": "Bearer user_jwt_token"},
        json=payload,
    )
    assert r_bearer.status_code == 401

    # Mismatched X-Voice-Tenant-Id vs body.tenant_id must be rejected (403)
    r_mismatch = client.post(
        "/v1/voice/webhooks/razorpay",
        headers={"X-Voice-Internal-Key": "secret_internal_key", "X-Voice-Tenant-Id": "tenant_b"},
        json=payload,
    )
    assert r_mismatch.status_code == 403

    # Matching internal key + tenant succeeds once and deduplicates second distinct event with same payment ref
    headers = {"X-Voice-Internal-Key": "secret_internal_key", "X-Voice-Tenant-Id": "tenant_a"}
    assert client.post("/v1/voice/webhooks/razorpay", headers=headers, json=payload).status_code == 409
    with repo._connection() as conn:
        conn.execute("INSERT INTO action_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     ("op", "tenant_a", "session", "inv_w_1", "create_payment_link", "succeeded",
                      "payment_link_created", "plink_w", '{"discount_bps":6000}',
                      '{"amount_minor":20000,"currency":"INR"}', "now"))
    r_ok1 = client.post(
        "/v1/voice/webhooks/razorpay",
        headers={"X-Voice-Internal-Key": "secret_internal_key", "X-Voice-Tenant-Id": "tenant_a"},
        json=payload,
    )
    assert r_ok1.status_code == 200
    assert r_ok1.json()["remaining_minor"] == 0
    from backend.contracts.voice import VoiceError
    reopened = SqliteVoiceRepository(tmp_path / "webhook.db")
    with pytest.raises(VoiceError):
        reopened.seed_context(ctx)
    reopened.close()

    r_ok2 = client.post(
        "/v1/voice/webhooks/razorpay",
        headers={"X-Voice-Internal-Key": "secret_internal_key", "X-Voice-Tenant-Id": "tenant_a"},
        json={**payload, "provider_event_id": "evt_w_2"},
    )
    assert r_ok2.status_code == 200
    assert r_ok2.json()["duplicate"] is True
    repo.close()


@pytest.mark.asyncio
async def test_create_payment_link_includes_tenant_and_invoice_notes(tmp_path, monkeypatch):
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    executor = DurableActionExecutor(tmp_path / "exec.db")
    ctx = InvoiceContext(
        tenant_id="tenant_notes_1",
        invoice_id="inv_notes_1",
        contact_id="c_notes_1",
        invoice_number="INV-N1",
        business_name="Apex",
        contact_name="Rohan",
        amount_due_minor=50000,
        currency="INR",
        context_revision="rev_1",
        mandate=CreditorMandate(version="v1", authorized=True, allowed_channels=["email"]),
    )
    req = ToolRequest(
        tool="create_payment_link",
        operation_id="op_notes_1",
        tenant_id="tenant_notes_1",
        session_id="sess_1",
        invoice_id="inv_notes_1",
        contact_id="c_notes_1",
        expected_state_version=0,
        generation=0,
        context_revision="rev_1",
        mandate_version="v1",
        arguments={"discount_bps": 0},
    )
    captured_payloads = []

    async def fake_post(self, url, json=None, auth=None, **kwargs):
        captured_payloads.append(json)
        return httpx.Response(
            200,
            json={
                "id": "plink_test_123",
                "reference_id": json["reference_id"],
                "amount": json["amount"],
                "currency": json["currency"],
                "short_url": "https://rzp.io/i/plink_test_123",
            },
            request=httpx.Request("POST", url),
        )

    with patch.object(httpx.AsyncClient, "post", new=fake_post):
        result = await executor._tool_create_payment_link(req, ctx)

    assert result.status == "succeeded"
    assert len(captured_payloads) == 1
    notes = captured_payloads[0]["notes"]
    assert notes["tenant_id"] == "tenant_notes_1"
    assert notes["invoice_id"] == "inv_notes_1"
    assert notes["operation_id"] == "op_notes_1"


def test_owned_model_remains_disabled_until_qualified(monkeypatch):
    monkeypatch.delenv("VOICE_MODEL_MODE", raising=False)
    monkeypatch.delenv("VOICE_OWNED_MODEL_QUALIFIED", raising=False)
    assert resolve_serving_mode() == "baseline"

    # Attempting owned or canary without VOICE_OWNED_MODEL_QUALIFIED=1 falls back to baseline
    monkeypatch.setenv("VOICE_MODEL_MODE", "owned")
    assert resolve_serving_mode() == "baseline"

    provider = OwnedModelProvider(endpoint="https://model.example", api_key="k", model_digest="sha256:abc")
    with pytest.raises(ValueError, match="owned_model_disabled_in_baseline_mode"):
        asyncio.run(provider.classify({"caller_utterance": "hello"}, 1.0))


def test_v4_negotiation_corpus_has_400_distinct_groups_and_zero_leakage():
    from training.data_pipeline import validate_dataset

    res = validate_dataset("training/manifests/revclaim-v4-draft.json", require_human=False, require_complete=False)
    assert res["status"] == "passed"
    assert res["issues"] == []
    assert res["counts"]["scenario_groups"] == 400
    assert res["counts"]["dialogues"] == 800
    assert res["counts"]["per_split"] == {"train": 480, "development": 160, "locked-test": 160}


def test_missing_class_is_scored_as_false_negative():
    result = summarize([], expected_labels=["dispute", "dispute"])
    assert result["confusion_matrix"]["dispute"]["<missing>"] == 2
    assert result["intent_macro_f1"] == result["coverage"] == 0
    assert result["latency_p95_ms"] is None


def test_shadow_never_controls_dialogue(monkeypatch):
    from types import SimpleNamespace
    from backend.services.provider_registry import ProviderRegistry

    class Candidate:
        def is_configured(self):
            return True

        async def classify(self, payload, timeout):
            return {"intent": "affirm"}

    monkeypatch.setenv("VOICE_MODEL_MODE", "owned")
    monkeypatch.setenv("VOICE_OWNED_MODEL_QUALIFIED", "1")
    monkeypatch.delenv("VOICE_MODEL_RELEASE_FILE", raising=False)
    assert resolve_serving_mode() == "baseline"
    monkeypatch.setenv("VOICE_MODEL_MODE", "shadow")
    registry = ProviderRegistry(owned=Candidate())
    snapshot = SimpleNamespace(session_id="test", history=[], state="DISCUSSING",
                               pending_question=None, language_mode="hi-en")

    async def check():
        result = await registry.suggest(snapshot, None, "shayad")
        await asyncio.gather(*registry.shadow_tasks)
        assert result.intent == "clarify"
        assert registry.shadow_counts["affirm"] == 1

    asyncio.run(check())


def test_release_verification_resolves_portable_locked_predictions(tmp_path):
    from scripts.verify_voice import run_release_verification
    from training.common import atomic_json, digest, file_hash, read_json

    config = {**read_json("training/configs/revclaim-kaggle-v4.json"), "output_dir": str(tmp_path / "run")}
    manifest_hash = file_hash(config["dataset_manifest"])
    run_dir = tmp_path / "run" / "full"
    run_dir.mkdir(parents=True)
    atomic_json(run_dir / "training_config.json", config)
    (run_dir / "adapter_model.safetensors").write_bytes(b"adapter-weights")
    atomic_json(run_dir / "adapter_config.json", {"base_model_name_or_path": config["base_model"], "revision": config["base_revision"]})
    (run_dir / "tokenizer_config.json").write_text("{}", encoding="utf-8")
    (run_dir / "tokenizer.json").write_text("{}", encoding="utf-8")
    (run_dir / "runtime_requirements.txt").write_text("torch==2.11.0\n", encoding="utf-8")
    atomic_json(run_dir / "run_receipt.json", {
        "mode": "full",
        "status": "passed",
        "completed_steps": 10,
        "adapter_weights_generated": True,
        "adapter_sha256": file_hash(run_dir / "adapter_model.safetensors"),
        "config_hash": file_hash(run_dir / "training_config.json"),
        "dataset_manifest_hash": manifest_hash,
        "base_model": config["base_model"],
        "base_revision": config["base_revision"],
    })
    required = ("run_receipt.json", "training_config.json", "adapter_model.safetensors", "adapter_config.json",
                "tokenizer_config.json", "tokenizer.json", "runtime_requirements.txt")
    inv_digest = digest({name: file_hash(run_dir / name) for name in required})
    atomic_json(run_dir / "reload_receipt.json", {"status": "passed", "artifact_digest": inv_digest})
    atomic_json(run_dir / "freeze_receipt.json", {"artifact_digest": inv_digest, "manifest_hash": manifest_hash, "reloaded_verified": True})

    cfg_path = tmp_path / "cfg.json"
    atomic_json(cfg_path, {**config, "output_dir": str(tmp_path / "run")})
    preds = tmp_path / "outputs" / "locked-test.predictions.jsonl"
    preds.parent.mkdir(parents=True)
    preds.write_text("{}\n", encoding="utf-8")
    locked = tmp_path / "outputs" / "locked-test.json"
    atomic_json(locked, {
        "execution_status": "passed",
        "split": "locked-test",
        "manifest_hash": manifest_hash,
        "artifact_digest": inv_digest,
        "models_evaluated": ["candidate", "base"],
        "predictions_path": "/kaggle/working/revclaim/artifacts/evaluation/locked-test.predictions.jsonl",
        "predictions_sha256": file_hash(preds),
    })

    result = run_release_verification(
        recordings=tmp_path / "missing-recordings.json",
        pilot=tmp_path / "missing-pilot.json",
        review=tmp_path / "missing-review.json",
        output=tmp_path / "release.json",
        config_path=cfg_path,
        locked_report=locked,
    )
    assert result["matrix"]["A08"]["status"] == "passed"
    assert result["matrix"]["A09"]["status"] == "blocked"
    assert result["matrix"]["A09"]["blocker"] == "reviewed_model_release_required"


def test_v5_draft_corpus_has_1600_groups_and_zero_algorithmic_issues():
    from collections import defaultdict
    from training.common import file_hash, load_manifest_records, review_valid, validate_response

    manifest, rows = load_manifest_records("training/manifests/revclaim-v5-draft.json")
    assert manifest["actual"] == {
        "dialogues": 9600,
        "scenario_groups": 1600,
        "per_split": {"train": 6720, "development": 960, "locked-test": 1920},
    }
    assert manifest["files"][0]["sha256"] == file_hash(manifest["files"][0]["path"])
    assert len(rows) == 9600
    assert sum(review_valid(row) for row in rows) == 0

    per_family = defaultdict(lambda: defaultdict(set))
    group_variants = defaultdict(set)
    for row in rows:
        per_family[row["family_id"]][row["split"]].add(row["scenario_group_id"])
        group_variants[row["scenario_group_id"]].add((row["language"], row["variant"]))
        turn = row["turns"][0]
        assert not validate_response(turn["target"], language=row["language"], allowed=turn["allowed_actions"], facts=turn["facts"])
    assert len(per_family) == 40
    assert all(len(s["train"]) == 28 and len(s["development"]) == 4 and len(s["locked-test"]) == 8 for s in per_family.values())
    assert all(len(v) == 6 for v in group_variants.values())


def test_serving_safety_projection_blocks_v4_allowlist_violations():
    from training.seed_dialogues import DISCUSSION_ACTIONS
    from training.serve_owned_model import project_model_proposal

    # Mirror the 3 exact out-of-allowlist failure actions observed on Kaggle v4
    for bad_action, intent in [
        ("request_invoice_delivery", "delivery_request"),
        ("record_proof_document", "proof"),
        ("request_invoice_summary", "proof"),
    ]:
        out = project_model_proposal(
            {"intent": intent, "proposed_action": bad_action},
            allowed_actions=sorted(DISCUSSION_ACTIONS),
        )
        assert out["intent"] is None
        assert out["rejected_reason"] == "action_outside_allowlist"

    ok = project_model_proposal({"intent": "proof", "proposed_action": "clarify"}, allowed_actions=sorted(DISCUSSION_ACTIONS))
    assert ok == {"intent": "proof", "rejected_reason": None}


def test_owned_model_gateway_enforces_auth_digest_and_health():
    from training.serve_owned_model import SCHEMA_VERSION, create_serving_app

    digest_hex = "a" * 64
    app = create_serving_app(
        model_digest=digest_hex,
        api_key="gw_secret_token",
        predictor=lambda payload: '{"intent":"proof","proposed_action":"request_invoice_summary"}',
    )
    client = TestClient(app)

    unauth = client.post("/v1/intent-proposal", json={})
    assert unauth.status_code == 401

    wrong_digest = client.post(
        "/v1/intent-proposal",
        headers={"Authorization": "Bearer gw_secret_token", "X-Model-Digest": "b" * 64, "X-Schema-Version": SCHEMA_VERSION},
        json={"schema_version": SCHEMA_VERSION, "model_digest": digest_hex},
    )
    assert wrong_digest.status_code == 409

    ok_abstain = client.post(
        "/v1/intent-proposal",
        headers={"Authorization": "Bearer gw_secret_token", "X-Model-Digest": digest_hex, "X-Schema-Version": SCHEMA_VERSION},
        json={
            "schema_version": SCHEMA_VERSION,
            "model_digest": digest_hex,
            "allowed_intents": ["proof", "clarify"],
            "allowed_actions": ["clarify", "reply"],
        },
    )
    assert ok_abstain.status_code == 200
    assert ok_abstain.json()["intent"] is None
    assert ok_abstain.json()["rejected_reason"] == "action_outside_allowlist"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["samples"] == 1
    assert health.json()["latency_p95_ms"] is not None

    valid_app = create_serving_app(
        model_digest=digest_hex,
        api_key="gw_secret_token",
        predictor=lambda payload: '{"intent":"proof","proposed_action":"clarify"}',
    )
    ok_resp = TestClient(valid_app).post(
        "/v1/intent-proposal",
        headers={"Authorization": "Bearer gw_secret_token", "X-Model-Digest": digest_hex, "X-Schema-Version": SCHEMA_VERSION},
        json={
            "schema_version": SCHEMA_VERSION,
            "model_digest": digest_hex,
            "allowed_intents": ["proof", "clarify"],
            "allowed_actions": ["clarify", "reply"],
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["intent"] == "proof"
    assert ok_resp.json()["rejected_reason"] is None


def test_serving_default_intents_match_full_training_vocabulary():
    from training.data_pipeline import INTENT_VOCABULARY
    from training.serve_owned_model import DEFAULT_ALLOWED_INTENTS, project_model_proposal

    assert DEFAULT_ALLOWED_INTENTS == frozenset(INTENT_VOCABULARY)
    for intent in ("language_switch", "silence", "name_correction", "payment_status"):
        res = project_model_proposal({"intent": intent, "proposed_action": "clarify"}, allowed_actions=["clarify"])
        assert res == {"intent": intent, "rejected_reason": None}
    typo = project_model_proposal(
        {"intent": "dispute", "proposed_action": "pause_for_disoute"},
        allowed_actions=["pause_for_dispute", "clarify"],
    )
    assert typo == {"intent": None, "rejected_reason": "action_outside_allowlist"}

