import { Pool, QueryResultRow } from "pg";
import { Debtor, Invoice, InvoiceStatus, RiskTier } from "@/lib/types";

declare global {
  var __revclaimNeonPool: Pool | undefined;
}

export function isNeonDatabaseConfigured(): boolean {
  return Boolean(process.env.DATABASE_URL);
}

export function getNeonPool(): Pool {
  const connectionString = process.env.DATABASE_URL;
  if (!connectionString) {
    throw new Error("DATABASE_URL is not configured for Neon PostgreSQL.");
  }
  if (!globalThis.__revclaimNeonPool) {
    globalThis.__revclaimNeonPool = new Pool({
      connectionString,
      max: 5,
      idleTimeoutMillis: 20_000,
      connectionTimeoutMillis: 10_000,
    });
  }
  return globalThis.__revclaimNeonPool;
}

export async function queryNeon<T extends QueryResultRow = QueryResultRow>(
  sql: string,
  params: unknown[] = []
): Promise<T[]> {
  const pool = getNeonPool();
  const result = await pool.query<T>(sql, params);
  return result.rows;
}

export interface WorkspaceProfile {
  orgId: string;
  fullName: string;
  email: string | null;
  companyName: string | null;
  role: string;
}

export async function bootstrapUserWorkspace(input: {
  userId: string;
  email?: string | null;
  name?: string | null;
  avatarUrl?: string | null;
  companyName?: string | null;
}): Promise<WorkspaceProfile> {
  const rows = await queryNeon<{
    org_id: string;
    full_name: string;
    email: string | null;
    company_name: string | null;
    role: string;
  }>(
    `SELECT org_id::text, full_name, email, company_name, role
     FROM public.bootstrap_user_workspace($1::uuid, $2, $3, $4, $5)`,
    [
      input.userId,
      input.email ?? null,
      input.name ?? null,
      input.avatarUrl ?? null,
      input.companyName ?? "RevClaim Workspace",
    ]
  );
  if (!rows[0]) {
    throw new Error("Failed to initialize Neon workspace for user.");
  }
  return {
    orgId: rows[0].org_id,
    fullName: rows[0].full_name,
    email: rows[0].email,
    companyName: rows[0].company_name,
    role: rows[0].role,
  };
}

export async function resolveUserOrgId(user: {
  userId: string;
  email?: string | null;
  name?: string | null;
  avatarUrl?: string | null;
}): Promise<string> {
  const existing = await queryNeon<{ org_id: string }>(
    `SELECT org_id::text FROM public.profiles WHERE id = $1::uuid LIMIT 1`,
    [user.userId]
  );
  if (existing[0]?.org_id) {
    return existing[0].org_id;
  }
  const created = await bootstrapUserWorkspace(user);
  return created.orgId;
}

interface JoinedInvoiceRow extends QueryResultRow {
  id: string;
  invoice_number: string;
  debtor_id: string;
  amount_due: string | number;
  currency: string;
  due_date: string;
  days_past_due: number;
  deliverable_summary: string;
  status: string;
  payment_link_url: string | null;
  ptp_amount: string | number | null;
  ptp_date: string | null;
  created_at: string;
  updated_at: string;
  d_company_name: string | null;
  d_contact_person: string | null;
  d_phone: string | null;
  d_email: string | null;
  d_risk_tier: string | null;
  d_created_at: string | null;
}

function mapInvoiceRow(row: JoinedInvoiceRow): Invoice {
  const riskTier = (["LOW", "MEDIUM", "CRITICAL"].includes(row.d_risk_tier || "")
    ? row.d_risk_tier
    : row.d_risk_tier === "HIGH"
      ? "CRITICAL"
      : "MEDIUM") as RiskTier;

  const debtor: Debtor | undefined = row.d_company_name
    ? {
        id: row.debtor_id,
        companyName: row.d_company_name,
        contactPerson: row.d_contact_person || row.d_company_name,
        phone: row.d_phone || "",
        email: row.d_email || "",
        riskTier,
        createdAt: row.d_created_at || row.created_at,
      }
    : undefined;

  const normalizedStatus = (row.status === "SETTLED"
    ? "RECOVERED"
    : row.status === "ESCALATED"
      ? "LEGAL_ESCALATED"
      : row.status) as InvoiceStatus;

  return {
    id: row.id,
    invoiceNumber: row.invoice_number,
    debtorId: row.debtor_id,
    debtor,
    debtorName: debtor?.contactPerson,
    debtorCompany: debtor?.companyName,
    debtorPhone: debtor?.phone,
    debtorEmail: debtor?.email,
    amountDue: Number(row.amount_due),
    amount: Number(row.amount_due),
    currency: row.currency || "INR",
    dueDate: String(row.due_date).slice(0, 10),
    daysPastDue: row.days_past_due,
    daysOverdue: row.days_past_due,
    deliverableSummary: row.deliverable_summary,
    description: row.deliverable_summary,
    status: normalizedStatus,
    paymentLinkUrl: row.payment_link_url || undefined,
    ptpAmount: row.ptp_amount != null ? Number(row.ptp_amount) : undefined,
    ptpDate: row.ptp_date ? String(row.ptp_date).slice(0, 10) : undefined,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

export async function listInvoicesForOrg(orgId: string): Promise<Invoice[]> {
  const rows = await queryNeon<JoinedInvoiceRow>(
    `SELECT
       i.id::text,
       i.invoice_number,
       i.debtor_id::text,
       i.amount_due,
       i.currency,
       i.due_date::text,
       i.days_past_due,
       i.deliverable_summary,
       i.status,
       i.payment_link_url,
       i.ptp_amount,
       i.ptp_date::text,
       i.created_at::text,
       i.updated_at::text,
       d.company_name AS d_company_name,
       d.contact_person AS d_contact_person,
       d.phone AS d_phone,
       d.email AS d_email,
       d.risk_tier AS d_risk_tier,
       d.created_at::text AS d_created_at
     FROM public.invoices i
     JOIN public.debtors d ON d.id = i.debtor_id AND d.org_id = i.org_id
     WHERE i.org_id = $1::uuid
     ORDER BY i.days_past_due DESC, i.created_at DESC`,
    [orgId]
  );
  return rows.map(mapInvoiceRow);
}

export async function createInvoiceForOrg(
  orgId: string,
  input: {
    invoiceNumber: string;
    debtorName: string;
    debtorCompany: string;
    debtorPhone?: string;
    debtorEmail?: string;
    amountDue: number;
    currency?: string;
    dueDate: string;
    daysPastDue?: number;
    deliverableSummary: string;
    evidenceObjectKey?: string;
  }
): Promise<Invoice> {
  const pool = getNeonPool();
  const client = await pool.connect();
  try {
    await client.query("BEGIN");
    const debtorRes = await client.query<{ id: string }>(
      `INSERT INTO public.debtors (org_id, company_name, contact_person, phone, email, risk_tier)
       VALUES ($1::uuid, $2, $3, $4, $5, $6)
       RETURNING id::text`,
      [
        orgId,
        input.debtorCompany || input.debtorName,
        input.debtorName || input.debtorCompany,
        input.debtorPhone || null,
        input.debtorEmail || null,
        (input.daysPastDue ?? 0) > 30 ? "CRITICAL" : (input.daysPastDue ?? 0) > 15 ? "MEDIUM" : "LOW",
      ]
    );
    const debtorId = debtorRes.rows[0].id;
    const invRes = await client.query<{ id: string }>(
      `INSERT INTO public.invoices (
         org_id, debtor_id, invoice_number, amount_due, currency,
         due_date, days_past_due, deliverable_summary, status, evidence_object_key
       ) VALUES ($1::uuid, $2::uuid, $3, $4, $5, $6::date, $7, $8, 'OVERDUE', $9)
       RETURNING id::text`,
      [
        orgId,
        debtorId,
        input.invoiceNumber,
        input.amountDue,
        input.currency || "INR",
        input.dueDate,
        Math.max(0, Math.trunc(input.daysPastDue ?? 0)),
        input.deliverableSummary,
        input.evidenceObjectKey || null,
      ]
    );
    await client.query("COMMIT");

    const rows = await queryNeon<JoinedInvoiceRow>(
      `SELECT
         i.id::text, i.invoice_number, i.debtor_id::text, i.amount_due, i.currency,
         i.due_date::text, i.days_past_due, i.deliverable_summary, i.status,
         i.payment_link_url, i.ptp_amount, i.ptp_date::text, i.created_at::text, i.updated_at::text,
         d.company_name AS d_company_name, d.contact_person AS d_contact_person,
         d.phone AS d_phone, d.email AS d_email, d.risk_tier AS d_risk_tier, d.created_at::text AS d_created_at
       FROM public.invoices i
       JOIN public.debtors d ON d.id = i.debtor_id
       WHERE i.id = $1::uuid AND i.org_id = $2::uuid`,
      [invRes.rows[0].id, orgId]
    );
    return mapInvoiceRow(rows[0]);
  } catch (err) {
    await client.query("ROLLBACK").catch(() => {});
    throw err;
  } finally {
    client.release();
  }
}

export async function recordStorageObjectMetadata(input: {
  orgId: string;
  invoiceId?: string | null;
  bucketName: string;
  objectKey: string;
  fileName: string;
  contentType: string;
  sizeBytes: number;
  uploadedBy: string;
}) {
  const rows = await queryNeon<{
    id: string;
    object_key: string;
    file_name: string;
    content_type: string;
    size_bytes: string;
    created_at: string;
  }>(
    `INSERT INTO public.storage_objects (
       org_id, invoice_id, bucket_name, object_key, file_name, content_type, size_bytes, uploaded_by
     ) VALUES ($1::uuid, $2::uuid, $3, $4, $5, $6, $7, $8::uuid)
     ON CONFLICT (object_key) DO UPDATE
     SET file_name = EXCLUDED.file_name,
         content_type = EXCLUDED.content_type,
         size_bytes = EXCLUDED.size_bytes
     RETURNING id::text, object_key, file_name, content_type, size_bytes::text, created_at::text`,
    [
      input.orgId,
      input.invoiceId || null,
      input.bucketName,
      input.objectKey,
      input.fileName,
      input.contentType,
      Math.max(0, Math.trunc(input.sizeBytes)),
      input.uploadedBy,
    ]
  );
  return rows[0];
}

export async function listStorageObjectsForOrg(orgId: string) {
  return queryNeon<{
    id: string;
    bucket_name: string;
    object_key: string;
    file_name: string;
    content_type: string;
    size_bytes: string;
    invoice_id: string | null;
    created_at: string;
  }>(
    `SELECT id::text, bucket_name, object_key, file_name, content_type, size_bytes::text, invoice_id::text, created_at::text
     FROM public.storage_objects
     WHERE org_id = $1::uuid
     ORDER BY created_at DESC
     LIMIT 50`,
    [orgId]
  );
}
