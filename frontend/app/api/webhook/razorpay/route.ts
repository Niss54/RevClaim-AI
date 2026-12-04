import { NextRequest, NextResponse } from "next/server";
import { verifyRazorpayWebhookSignature } from "@/lib/razorpay";
import { backendBaseUrl } from "@/lib/voice-client";

export async function POST(req: NextRequest) {
  const rawBody = await req.text();
  if (!verifyRazorpayWebhookSignature(rawBody, req.headers.get("x-razorpay-signature")).valid) {
    return NextResponse.json({ error: "Invalid webhook signature" }, { status: 401 });
  }

  let payload: Record<string, unknown>;
  try {
    payload = JSON.parse(rawBody);
  } catch {
    return NextResponse.json({ error: "Invalid JSON payload" }, { status: 400 });
  }

  const eventType = String(payload.event || "");
  if (eventType !== "payment_link.paid" && eventType !== "payment.captured") {
    return NextResponse.json({ success: true, ignored: true, event: eventType }, { status: 200 });
  }

  const payloadMap = payload.payload as Record<string, Record<string, Record<string, unknown>>> | undefined;
  const paymentEntity = payloadMap?.payment?.entity;
  const paymentLinkEntity = payloadMap?.payment_link?.entity;
  const primaryEntity = paymentLinkEntity || paymentEntity;

  const notes = {
    ...((paymentLinkEntity?.notes as Record<string, unknown> | undefined) || {}),
    ...((paymentEntity?.notes as Record<string, unknown> | undefined) || {}),
  };
  for (const key of ["tenant_id", "invoice_id"]) {
    const link = (paymentLinkEntity?.notes as Record<string, unknown> | undefined)?.[key];
    const payment = (paymentEntity?.notes as Record<string, unknown> | undefined)?.[key];
    if (link && payment && link !== payment) {
      return NextResponse.json({error: "Payment and link disagree."}, {status: 422});
    }
  }
  const tenantId = String(notes.tenant_id || notes.tenantId || "").trim();
  const invoiceId = String(notes.invoice_id || notes.invoiceId || "").trim();
  const amountMinor = Number(
    paymentEntity?.amount ?? paymentLinkEntity?.amount_paid ?? paymentLinkEntity?.amount ?? 0
  );
  const currency = String(primaryEntity?.currency || "").trim();
  const paymentId = String(paymentEntity?.id || "").trim();
  const paymentLinkId = String(paymentLinkEntity?.id || "").trim();
  const providerReference = paymentId || paymentLinkId;
  const providerEventId =
    req.headers.get("x-razorpay-event-id") ||
    `${eventType}:${providerReference || "unknown"}`;

  if (!tenantId || !invoiceId || !providerReference || !currency || (paymentEntity && paymentEntity.currency !== currency) || !Number.isSafeInteger(amountMinor) || amountMinor <= 0) {
    return NextResponse.json(
      { success: false, error: "Webhook missing tenant_id, invoice_id, payment identity, or valid amount." },
      { status: 422 }
    );
  }

  const internalKey = process.env.VOICE_INTERNAL_API_KEY || "";
  if (!internalKey) {
    return NextResponse.json(
      { success: false, error: "Authoritative payment reconciliation key is not configured." },
      { status: 503 }
    );
  }

  const upstream = await fetch(`${backendBaseUrl()}/v1/voice/webhooks/razorpay`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Voice-Internal-Key": internalKey,
      "X-Voice-Tenant-Id": tenantId,
    },
    body: JSON.stringify({
      provider_event_id: providerEventId,
      tenant_id: tenantId,
      invoice_id: invoiceId,
      amount_minor: amountMinor,
      currency,
      event_type: eventType,
      provider_reference: providerReference,
      payment_link_id: paymentLinkId || null,
    }),
  });

  const result = await upstream.json().catch(() => ({ error: "Invalid reconciliation response" }));
  return NextResponse.json(result, { status: upstream.status });
}
