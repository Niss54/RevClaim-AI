"""Read invoice facts from Supabase or Neon PostgreSQL and authorizations from an operator-owned mandate file."""
import json
import os
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID

import httpx

try:
    from backend.contracts.voice import CreditorMandate, InvoiceContext, VoiceError
    from backend.services.voice_repository import SqliteVoiceRepository
except ImportError:
    from contracts.voice import CreditorMandate, InvoiceContext, VoiceError
    from services.voice_repository import SqliteVoiceRepository


def _build_verified_context(
    *,
    tenant_id: str,
    invoice_id: str,
    org_id: str,
    org_row_id: str,
    org_name: str,
    contact_org_id: str,
    contact_id: str,
    row_invoice_id: str,
    row_debtor_id: str,
    invoice_number: str,
    amount_due_raw,
    currency: str,
    due_date: str,
    deliverable_summary: str,
    status: str,
    updated_at: str,
    contact_person: str,
    contact_phone: str | None,
    contact_email: str | None,
) -> tuple[InvoiceContext, str | None, str | None]:
    if (org_id, org_row_id, contact_org_id, row_invoice_id, row_debtor_id) != (
        tenant_id,
        tenant_id,
        tenant_id,
        invoice_id,
        contact_id,
    ):
        raise VoiceError("forbidden", "Ledger associations disagree")
    if status not in {"OVERDUE", "CALLING", "IN_NEGOTIATION", "PTP_AGREED", "PTP_COMMITTED"}:
        raise VoiceError("policy_rejected", "This invoice is not eligible for collection")
    amount = Decimal(str(amount_due_raw)) * 100
    if not amount.is_finite() or amount != amount.to_integral_value() or amount <= 0:
        raise VoiceError("invalid_input", "Invalid ledger amount")
    mandate_path = os.getenv("VOICE_MANDATES_FILE")
    if not mandate_path:
        raise VoiceError("policy_rejected", "Creditor mandate file is not configured")
    entries = json.loads(Path(mandate_path).read_text(encoding="utf-8"))
    grant = entries.get(tenant_id, {}).get(invoice_id)
    if not grant or grant["contact_id"] != contact_id:
        raise VoiceError("policy_rejected", "No matching creditor mandate")
    expiry = datetime.fromisoformat(grant["expires_at"].replace("Z", "+00:00"))
    if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
        raise VoiceError("policy_rejected", "Creditor mandate has expired")
    mandate = CreditorMandate(**grant["mandate"])
    if not mandate.authorized or not mandate.version:
        raise VoiceError("policy_rejected", "Creditor mandate is inactive")
    # Only destinations explicitly verified by the creditor may leave this service.
    verified = grant.get("verified_destinations", {})
    email = contact_email if contact_email and contact_email == verified.get("email") else None
    phone = contact_phone if contact_phone and contact_phone == verified.get("phone") else None
    context = InvoiceContext(
        tenant_id,
        invoice_id,
        contact_id,
        invoice_number,
        org_name,
        contact_person,
        int(amount),
        currency,
        updated_at,
        mandate,
        deliverable_summary,
        due_date,
        verified_channels=[name for name, value in (("email", email), ("phone", phone)) if value],
    )
    return context, phone, email


def _validate_uuid_pair(tenant_id: str, invoice_id: str) -> None:
    try:
        if str(UUID(tenant_id)) != tenant_id or str(UUID(invoice_id)) != invoice_id:
            raise ValueError
    except (TypeError, ValueError):
        raise VoiceError("not_found", "Invoice not found") from None


class _LedgerVoiceBase(SqliteVoiceRepository):
    """Shared contract methods for remote ledger-backed voice repositories."""

    async def resolve_contact_id(self, tenant_id, invoice_id):
        return await self._refresh(tenant_id, invoice_id)

    async def get_context(self, tenant_id, invoice_id, contact_id):
        await self._refresh(tenant_id, invoice_id)
        return await super().get_context(tenant_id, invoice_id, contact_id)


class SupabaseVoiceRepository(_LedgerVoiceBase):
    """Refresh context on every decision. SQLite retains call state and durable suppression."""

    async def _refresh(self, tenant_id, invoice_id):
        _validate_uuid_pair(tenant_id, invoice_id)
        base = os.getenv("SUPABASE_URL", "").rstrip("/")
        token = os.getenv("VOICE_LEDGER_READ_TOKEN", "")
        key = os.getenv("SUPABASE_ANON_KEY", "")
        if not base.startswith("https://") or not key or not token:
            raise VoiceError("unavailable", "Invoice ledger reader is not configured")
        fields = (
            "id,org_id,debtor_id,invoice_number,amount_due,currency,due_date,deliverable_summary,status,updated_at,"
            "business:organizations(id,name),recipient:debtors(id,org_id,contact_person,phone,email)"
        )
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(
                    f"{base}/rest/v1/invoices",
                    params={"select": fields, "org_id": f"eq.{tenant_id}", "id": f"eq.{invoice_id}"},
                    headers={"apikey": key, "Authorization": f"Bearer {token}"},
                )
                response.raise_for_status()
                rows = json.loads(response.content, parse_float=Decimal)
            if not isinstance(rows, list) or len(rows) != 1:
                raise VoiceError("not_found", "Invoice not found")
            row = rows[0]
            org, contact = row["business"], row["recipient"]
            context, phone, email = _build_verified_context(
                tenant_id=tenant_id,
                invoice_id=invoice_id,
                org_id=row["org_id"],
                org_row_id=org["id"],
                org_name=org["name"],
                contact_org_id=contact["org_id"],
                contact_id=contact["id"],
                row_invoice_id=row["id"],
                row_debtor_id=row["debtor_id"],
                invoice_number=row["invoice_number"],
                amount_due_raw=row["amount_due"],
                currency=row["currency"],
                due_date=row["due_date"],
                deliverable_summary=row["deliverable_summary"],
                status=row["status"],
                updated_at=row["updated_at"],
                contact_person=contact["contact_person"],
                contact_phone=contact["phone"],
                contact_email=contact["email"],
            )
            self.seed_context(context, phone, email)
            return contact["id"]
        except VoiceError:
            raise
        except (httpx.HTTPError, OSError, KeyError, TypeError, ValueError, AttributeError, InvalidOperation):
            raise VoiceError("unavailable", "Could not verify current invoice and creditor mandate") from None


class NeonVoiceRepository(_LedgerVoiceBase):
    """Read authoritative invoice facts from Neon PostgreSQL and mandates from operator file."""

    async def _refresh(self, tenant_id, invoice_id):
        _validate_uuid_pair(tenant_id, invoice_id)
        dsn = os.getenv("DATABASE_URL", "").strip()
        if not dsn:
            raise VoiceError("unavailable", "Neon PostgreSQL reader is not configured")

        try:
            import psycopg

            with psycopg.connect(dsn, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT i.id::text, i.org_id::text, i.debtor_id::text, i.invoice_number,
                               i.amount_due, i.currency, i.due_date::text, i.deliverable_summary,
                               i.status, i.updated_at::text, o.id::text, o.name,
                               d.id::text, d.org_id::text, d.contact_person, d.phone, d.email
                        FROM public.invoices i
                        JOIN public.organizations o ON o.id = i.org_id
                        JOIN public.debtors d ON d.id = i.debtor_id
                        WHERE i.org_id = %s::uuid AND i.id = %s::uuid
                        LIMIT 1
                        """,
                        (tenant_id, invoice_id),
                    )
                    r = cur.fetchone()
            if not r:
                raise VoiceError("not_found", "Invoice not found")
            context, phone, email = _build_verified_context(
                tenant_id=tenant_id,
                invoice_id=invoice_id,
                org_id=r[1],
                org_row_id=r[10],
                org_name=r[11],
                contact_org_id=r[13],
                contact_id=r[12],
                row_invoice_id=r[0],
                row_debtor_id=r[2],
                invoice_number=r[3],
                amount_due_raw=r[4],
                currency=r[5],
                due_date=r[6],
                deliverable_summary=r[7],
                status=r[8],
                updated_at=r[9],
                contact_person=r[14],
                contact_phone=r[15],
                contact_email=r[16],
            )
            self.seed_context(context, phone, email)
            return r[12]
        except VoiceError:
            raise
        except Exception:
            raise VoiceError("unavailable", "Could not verify current invoice and creditor mandate") from None
