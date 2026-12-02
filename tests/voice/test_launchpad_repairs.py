"""Targeted regression tests for Launchpad production implementation repairs."""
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
    r_ok1 = client.post(
        "/v1/voice/webhooks/razorpay",
        headers={"X-Voice-Internal-Key": "secret_internal_key", "X-Voice-Tenant-Id": "tenant_a"},
        json=payload,
    )
    assert r_ok1.status_code == 200
    assert r_ok1.json()["remaining_minor"] == 30000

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
