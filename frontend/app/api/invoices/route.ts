import { NextRequest, NextResponse } from "next/server";
import { verifyNeonAuthRequest } from "@/lib/neon-auth-server";
import {
  createInvoiceForOrg,
  isNeonDatabaseConfigured,
  listInvoicesForOrg,
  resolveUserOrgId,
} from "@/lib/neon-db";

export async function GET(req: NextRequest) {
  const user = await verifyNeonAuthRequest(req);
  if (!user) {
    return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  }
  if (!isNeonDatabaseConfigured()) {
    return NextResponse.json({ error: "Neon database is not configured." }, { status: 503 });
  }

  try {
    const orgId = await resolveUserOrgId(user);
    const invoices = await listInvoicesForOrg(orgId);
    return NextResponse.json({
      success: true,
      count: invoices.length,
      source: "neon-postgres",
      orgId,
      invoices,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Failed to load invoices.";
    return NextResponse.json({ success: false, error: message }, { status: 500 });
  }
}

export async function POST(req: NextRequest) {
  const user = await verifyNeonAuthRequest(req);
  if (!user) {
    return NextResponse.json({ error: "Authentication required." }, { status: 401 });
  }
  if (!isNeonDatabaseConfigured()) {
    return NextResponse.json({ error: "Neon database is not configured." }, { status: 503 });
  }

  const body = (await req.json().catch(() => null)) as {
    invoiceNumber?: string;
    debtorName?: string;
    debtorCompany?: string;
    debtorPhone?: string;
    debtorEmail?: string;
    amount?: number;
    currency?: string;
    dueDate?: string;
    daysOverdue?: number;
    description?: string;
    evidenceObjectKey?: string;
  } | null;

  const amountNum = Number(body?.amount);
  const debtorName = (body?.debtorName || "").trim();
  const description = (body?.description || "").trim();
  if (!debtorName || !description || !Number.isFinite(amountNum) || amountNum <= 0) {
    return NextResponse.json(
      { success: false, error: "Valid debtorName, description, and positive amount are required." },
      { status: 400 }
    );
  }

  const orgId = await resolveUserOrgId(user);
  const daysPastDue = Math.max(0, Math.trunc(Number(body?.daysOverdue ?? 0)));
  const dueDate =
    body?.dueDate ||
    new Date(Date.now() - daysPastDue * 86_400_000).toISOString().slice(0, 10);
  const invoiceNumber =
    (body?.invoiceNumber || "").trim() ||
    `INV-${new Date().getFullYear()}-${Math.floor(1000 + Math.random() * 9000)}`;

  try {
    const invoice = await createInvoiceForOrg(orgId, {
      invoiceNumber,
      debtorName,
      debtorCompany: (body?.debtorCompany || debtorName).trim(),
      debtorPhone: body?.debtorPhone?.trim(),
      debtorEmail: body?.debtorEmail?.trim(),
      amountDue: amountNum,
      currency: body?.currency || "INR",
      dueDate,
      daysPastDue,
      deliverableSummary: description,
      evidenceObjectKey: body?.evidenceObjectKey?.trim(),
    });
    return NextResponse.json({ success: true, invoice }, { status: 201 });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Failed to create invoice.";
    return NextResponse.json({ success: false, error: message }, { status: 500 });
  }
}
