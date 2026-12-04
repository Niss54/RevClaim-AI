-- ============================================================================
-- RevClaim AI — Canonical Neon PostgreSQL 18 Schema, Functions, Triggers & RLS
-- Target: Neon Project holy-poetry-85916540 (branch: production)
-- Pairs with Neon Auth (neon_auth + pg_session_jwt) & Neon Object Storage
-- ============================================================================

BEGIN;

-- 1. Core Organizations (Tenants)
CREATE TABLE IF NOT EXISTS public.organizations (
    id UUID PRIMARY KEY DEFAULT COALESCE(auth.uid(), gen_random_uuid()),
    name TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'production',
    owner_user_id UUID REFERENCES neon_auth."user"(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. User Profiles linked 1:1 with Neon Auth users
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES neon_auth."user"(id) ON DELETE CASCADE,
    org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    full_name TEXT,
    email TEXT,
    avatar_url TEXT,
    company_name TEXT,
    role TEXT NOT NULL DEFAULT 'owner' CHECK (role IN ('owner', 'admin', 'collector', 'viewer')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Debtors (MSME Counterparties / Clients)
CREATE TABLE IF NOT EXISTS public.debtors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    company_name TEXT NOT NULL,
    contact_person TEXT NOT NULL,
    phone TEXT,
    email TEXT,
    risk_tier TEXT NOT NULL DEFAULT 'MEDIUM' CHECK (risk_tier IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Overdue Invoices
CREATE TABLE IF NOT EXISTS public.invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    debtor_id UUID NOT NULL REFERENCES public.debtors(id) ON DELETE CASCADE,
    invoice_number TEXT NOT NULL,
    amount_due NUMERIC(12,2) NOT NULL CHECK (amount_due >= 0),
    currency TEXT NOT NULL DEFAULT 'INR',
    due_date DATE NOT NULL,
    days_past_due INTEGER NOT NULL DEFAULT 0 CHECK (days_past_due >= 0),
    deliverable_summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OVERDUE' CHECK (
        status IN (
            'OVERDUE',
            'CALLING',
            'IN_NEGOTIATION',
            'PTP_AGREED',
            'PTP_COMMITTED',
            'PARTIAL',
            'SETTLED',
            'RECOVERED',
            'DISPUTED',
            'ESCALATED',
            'LEGAL_ESCALATED'
        )
    ),
    payment_link_url TEXT,
    payment_link_id TEXT,
    ptp_amount NUMERIC(12,2),
    ptp_date DATE,
    evidence_object_key TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (org_id, invoice_number)
);

-- 5. Voice & Recovery Call Sessions
CREATE TABLE IF NOT EXISTS public.call_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    invoice_id UUID NOT NULL REFERENCES public.invoices(id) ON DELETE CASCADE,
    provider TEXT NOT NULL DEFAULT 'gnani' CHECK (
        provider IN ('gnani', 'elevenlabs', 'sarvam', 'twilio', 'livekit', 'owned_vllm', 'mock')
    ),
    call_sid TEXT,
    status TEXT NOT NULL DEFAULT 'INITIATED' CHECK (
        status IN ('INITIATED', 'RINGING', 'IN_PROGRESS', 'COMPLETED', 'FAILED', 'NO_ANSWER', 'CLOSED')
    ),
    language_mode TEXT NOT NULL DEFAULT 'en-IN',
    transcript TEXT,
    recording_object_key TEXT,
    duration_seconds INTEGER NOT NULL DEFAULT 0 CHECK (duration_seconds >= 0),
    ai_summary TEXT,
    outcome TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Razorpay & Payment Settlements
CREATE TABLE IF NOT EXISTS public.settlements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    invoice_id UUID NOT NULL REFERENCES public.invoices(id) ON DELETE CASCADE,
    razorpay_payment_id TEXT UNIQUE,
    payment_link_id TEXT,
    amount_paid NUMERIC(12,2) NOT NULL CHECK (amount_paid > 0),
    currency TEXT NOT NULL DEFAULT 'INR',
    method TEXT,
    status TEXT NOT NULL DEFAULT 'CAPTURED' CHECK (status IN ('PENDING', 'CAPTURED', 'FAILED', 'REFUNDED')),
    settled_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Neon Object Storage Metadata (branch-paired with S3 bucket 'assets')
CREATE TABLE IF NOT EXISTS public.storage_objects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    invoice_id UUID REFERENCES public.invoices(id) ON DELETE SET NULL,
    bucket_name TEXT NOT NULL DEFAULT 'assets',
    object_key TEXT NOT NULL UNIQUE,
    file_name TEXT NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes BIGINT NOT NULL DEFAULT 0 CHECK (size_bytes >= 0),
    uploaded_by UUID REFERENCES neon_auth."user"(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Durable Idempotent Webhook Ledger
CREATE TABLE IF NOT EXISTS public.payment_webhook_events (
    provider_event_id TEXT PRIMARY KEY,
    org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    invoice_id UUID NOT NULL REFERENCES public.invoices(id) ON DELETE CASCADE,
    amount_minor BIGINT NOT NULL CHECK (amount_minor >= 0),
    currency TEXT NOT NULL DEFAULT 'INR',
    event_type TEXT NOT NULL,
    provider_reference TEXT NOT NULL,
    payment_link_id TEXT,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (org_id, provider_reference)
);

-- 9. Performance Indexes
CREATE INDEX IF NOT EXISTS idx_profiles_org_id ON public.profiles(org_id);
CREATE INDEX IF NOT EXISTS idx_debtors_org_id ON public.debtors(org_id);
CREATE INDEX IF NOT EXISTS idx_invoices_org_id ON public.invoices(org_id);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON public.invoices(org_id, status);
CREATE INDEX IF NOT EXISTS idx_invoices_due_order ON public.invoices(org_id, days_past_due DESC);
CREATE INDEX IF NOT EXISTS idx_call_sessions_invoice ON public.call_sessions(org_id, invoice_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_settlements_invoice ON public.settlements(org_id, invoice_id, settled_at DESC);
CREATE INDEX IF NOT EXISTS idx_storage_objects_org ON public.storage_objects(org_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_webhook_events_invoice ON public.payment_webhook_events(org_id, invoice_id);

-- 10. Database Functions & Triggers
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION public.current_org_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth
AS $$
    SELECT COALESCE(
        (SELECT org_id FROM public.profiles WHERE id = auth.uid() LIMIT 1),
        auth.organization_id(),
        auth.uid()
    );
$$;

CREATE OR REPLACE FUNCTION public.bootstrap_user_workspace(
    p_user_id UUID,
    p_email TEXT,
    p_name TEXT,
    p_avatar_url TEXT DEFAULT NULL,
    p_company_name TEXT DEFAULT 'RevClaim Workspace'
)
RETURNS TABLE (
    org_id UUID,
    full_name TEXT,
    email TEXT,
    company_name TEXT,
    role TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, neon_auth
AS $$
DECLARE
    v_display_name TEXT;
BEGIN
    IF auth.uid() IS NOT NULL AND auth.uid() <> p_user_id THEN
        RAISE EXCEPTION 'forbidden: caller uid does not match target user';
    END IF;

    v_display_name := COALESCE(NULLIF(BTRIM(p_name), ''), SPLIT_PART(COALESCE(p_email, 'owner'), '@', 1), 'RevClaim Owner');

    INSERT INTO public.organizations (id, name, owner_user_id)
    VALUES (p_user_id, COALESCE(NULLIF(BTRIM(p_company_name), ''), v_display_name || '''s Workspace'), p_user_id)
    ON CONFLICT (id) DO UPDATE
    SET owner_user_id = COALESCE(public.organizations.owner_user_id, EXCLUDED.owner_user_id),
        updated_at = NOW();

    INSERT INTO public.profiles (id, org_id, full_name, email, avatar_url, company_name, role)
    VALUES (p_user_id, p_user_id, v_display_name, p_email, p_avatar_url, COALESCE(NULLIF(BTRIM(p_company_name), ''), 'RevClaim Workspace'), 'owner')
    ON CONFLICT (id) DO UPDATE
    SET full_name = COALESCE(NULLIF(EXCLUDED.full_name, ''), public.profiles.full_name),
        email = COALESCE(NULLIF(EXCLUDED.email, ''), public.profiles.email),
        avatar_url = COALESCE(EXCLUDED.avatar_url, public.profiles.avatar_url),
        updated_at = NOW();

    RETURN QUERY
    SELECT p.org_id, p.full_name, p.email, p.company_name, p.role
    FROM public.profiles p
    WHERE p.id = p_user_id;
END;
$$;

CREATE OR REPLACE FUNCTION public.sync_invoice_on_settlement()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_due NUMERIC(12,2);
    v_paid NUMERIC(12,2);
BEGIN
    IF NEW.status <> 'CAPTURED' THEN
        RETURN NEW;
    END IF;

    SELECT amount_due INTO v_due
    FROM public.invoices
    WHERE id = NEW.invoice_id AND org_id = NEW.org_id;

    SELECT COALESCE(SUM(amount_paid), 0) INTO v_paid
    FROM public.settlements
    WHERE invoice_id = NEW.invoice_id AND org_id = NEW.org_id AND status = 'CAPTURED';

    IF v_due IS NOT NULL THEN
        UPDATE public.invoices
        SET status = CASE WHEN v_paid >= v_due THEN 'SETTLED' ELSE 'PARTIAL' END,
            updated_at = NOW()
        WHERE id = NEW.invoice_id AND org_id = NEW.org_id;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION public.get_recovery_summary(p_org_id UUID DEFAULT public.current_org_id())
RETURNS TABLE (
    total_invoices BIGINT,
    total_due NUMERIC,
    total_settled NUMERIC,
    overdue_count BIGINT,
    ptp_count BIGINT,
    settled_count BIGINT
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, auth
AS $$
BEGIN
    IF auth.uid() IS NOT NULL AND p_org_id <> public.current_org_id() THEN
        RAISE EXCEPTION 'forbidden: cross-tenant metrics access denied';
    END IF;

    RETURN QUERY
    SELECT
        COUNT(*)::BIGINT AS total_invoices,
        COALESCE(SUM(CASE WHEN i.status <> 'SETTLED' THEN i.amount_due ELSE 0 END), 0)::NUMERIC AS total_due,
        COALESCE((SELECT SUM(s.amount_paid) FROM public.settlements s WHERE s.org_id = p_org_id AND s.status = 'CAPTURED'), 0)::NUMERIC AS total_settled,
        COUNT(*) FILTER (WHERE i.status = 'OVERDUE')::BIGINT AS overdue_count,
        COUNT(*) FILTER (WHERE i.status IN ('PTP_AGREED', 'PTP_COMMITTED'))::BIGINT AS ptp_count,
        COUNT(*) FILTER (WHERE i.status = 'SETTLED')::BIGINT AS settled_count
    FROM public.invoices i
    WHERE i.org_id = p_org_id;
END;
$$;

DROP TRIGGER IF EXISTS trg_organizations_updated_at ON public.organizations;
CREATE TRIGGER trg_organizations_updated_at
BEFORE UPDATE ON public.organizations
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_profiles_updated_at ON public.profiles;
CREATE TRIGGER trg_profiles_updated_at
BEFORE UPDATE ON public.profiles
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_debtors_updated_at ON public.debtors;
CREATE TRIGGER trg_debtors_updated_at
BEFORE UPDATE ON public.debtors
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_invoices_updated_at ON public.invoices;
CREATE TRIGGER trg_invoices_updated_at
BEFORE UPDATE ON public.invoices
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_call_sessions_updated_at ON public.call_sessions;
CREATE TRIGGER trg_call_sessions_updated_at
BEFORE UPDATE ON public.call_sessions
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_settlement_sync_invoice ON public.settlements;
CREATE TRIGGER trg_settlement_sync_invoice
AFTER INSERT OR UPDATE ON public.settlements
FOR EACH ROW EXECUTE FUNCTION public.sync_invoice_on_settlement();

-- 11. Row-Level Security (RLS)
ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.debtors ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.call_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.settlements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.storage_objects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payment_webhook_events ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS org_owner_access ON public.organizations;
CREATE POLICY org_owner_access ON public.organizations
    FOR ALL
    TO authenticated
    USING (id = public.current_org_id() OR owner_user_id = auth.uid())
    WITH CHECK (id = public.current_org_id() OR owner_user_id = auth.uid());

DROP POLICY IF EXISTS profile_self_access ON public.profiles;
CREATE POLICY profile_self_access ON public.profiles
    FOR ALL
    TO authenticated
    USING (id = auth.uid() OR org_id = public.current_org_id())
    WITH CHECK (id = auth.uid());

DROP POLICY IF EXISTS debtors_tenant_isolation ON public.debtors;
CREATE POLICY debtors_tenant_isolation ON public.debtors
    FOR ALL
    TO authenticated
    USING (org_id = public.current_org_id())
    WITH CHECK (org_id = public.current_org_id());

DROP POLICY IF EXISTS invoices_tenant_isolation ON public.invoices;
CREATE POLICY invoices_tenant_isolation ON public.invoices
    FOR ALL
    TO authenticated
    USING (org_id = public.current_org_id())
    WITH CHECK (org_id = public.current_org_id());

DROP POLICY IF EXISTS call_sessions_tenant_isolation ON public.call_sessions;
CREATE POLICY call_sessions_tenant_isolation ON public.call_sessions
    FOR ALL
    TO authenticated
    USING (org_id = public.current_org_id())
    WITH CHECK (org_id = public.current_org_id());

DROP POLICY IF EXISTS settlements_tenant_isolation ON public.settlements;
CREATE POLICY settlements_tenant_isolation ON public.settlements
    FOR ALL
    TO authenticated
    USING (org_id = public.current_org_id())
    WITH CHECK (org_id = public.current_org_id());

DROP POLICY IF EXISTS storage_objects_tenant_isolation ON public.storage_objects;
CREATE POLICY storage_objects_tenant_isolation ON public.storage_objects
    FOR ALL
    TO authenticated
    USING (org_id = public.current_org_id())
    WITH CHECK (org_id = public.current_org_id());

DROP POLICY IF EXISTS payment_webhook_events_tenant_isolation ON public.payment_webhook_events;
CREATE POLICY payment_webhook_events_tenant_isolation ON public.payment_webhook_events
    FOR ALL
    TO authenticated
    USING (org_id = public.current_org_id())
    WITH CHECK (org_id = public.current_org_id());

-- 12. Schema & Role Privileges (Fail-Closed for Anonymous)
GRANT USAGE ON SCHEMA public TO authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anonymous;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.organizations,
    public.profiles,
    public.debtors,
    public.invoices,
    public.call_sessions,
    public.settlements,
    public.storage_objects,
    public.payment_webhook_events
TO authenticated;

REVOKE ALL ON FUNCTION public.current_org_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.bootstrap_user_workspace(UUID, TEXT, TEXT, TEXT, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.get_recovery_summary(UUID) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.sync_invoice_on_settlement() FROM PUBLIC;

GRANT EXECUTE ON FUNCTION public.current_org_id() TO authenticated;
GRANT EXECUTE ON FUNCTION public.bootstrap_user_workspace(UUID, TEXT, TEXT, TEXT, TEXT) TO authenticated;
GRANT EXECUTE ON FUNCTION public.get_recovery_summary(UUID) TO authenticated;

COMMIT;
