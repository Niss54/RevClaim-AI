import { getSupabase } from "./supabase";

function getOrCreateActionRequestId(action: string, invoiceId: string): { storageKey: string; requestId: string } {
  const storageKey = `revclaim_action_${action}_${invoiceId}`;
  if (typeof window !== "undefined" && window.sessionStorage) {
    const existing = window.sessionStorage.getItem(storageKey);
    if (existing) {
      return { storageKey, requestId: existing };
    }
    const fresh = crypto.randomUUID();
    window.sessionStorage.setItem(storageKey, fresh);
    return { storageKey, requestId: fresh };
  }
  return { storageKey, requestId: crypto.randomUUID() };
}

function clearActionRequestId(storageKey: string): void {
  if (typeof window !== "undefined" && window.sessionStorage) {
    window.sessionStorage.removeItem(storageKey);
  }
}

export async function requestInvoiceAction(action: "notify" | "call" | "checkout", invoiceId: string) {
  const session = await getSupabase()?.auth.getSession();
  const token = session?.data.session?.access_token;
  if (!token) throw new Error("Sign in to act on an invoice.");

  const { storageKey, requestId } = getOrCreateActionRequestId(action, invoiceId);
  const response = await fetch("/api/" + action, {
    method: "POST",
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    body: JSON.stringify({ invoiceId, requestId }),
  });

  const data = await response.json();
  // Clear idempotency key only on terminal outcomes (confirmed success or deterministic 4xx client rejection)
  if ((response.ok && data.success) || (response.status >= 400 && response.status < 500)) {
    clearActionRequestId(storageKey);
  }
  if (!response.ok || !data.success) throw new Error(data.error || "Action could not be confirmed.");
  return data;
}
