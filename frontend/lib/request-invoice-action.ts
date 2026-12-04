import { getNeonSession } from "./neon-auth-client";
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
  let token: string | undefined;
  let userId: string | undefined;

  const neon = await getNeonSession().catch(() => null);
  if (neon?.authenticated && neon.user?.id && neon.accessToken) {
    token = neon.accessToken;
    userId = neon.user.id;
  } else {
    const session = await getSupabase()?.auth.getSession();
    token = session?.data.session?.access_token;
    userId = session?.data.session?.user.id;
  }

  if (!token || !userId) throw new Error("Sign in to act on an invoice.");

  const { storageKey, requestId } = getOrCreateActionRequestId(userId + ":" + action, invoiceId);
  const response = await fetch("/api/" + action, {
    method: "POST",
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    body: JSON.stringify({ invoiceId, requestId }),
  });

  const data = await response.json();
  // Clear idempotency key only on terminal outcomes (confirmed success or deterministic 4xx client rejection)
  if ((response.ok && response.status !== 202 && data.success) || [400, 422].includes(response.status)) {
    clearActionRequestId(storageKey);
  }
  if (!response.ok || !data.success) throw new Error(data.error || "Action could not be confirmed.");
  if (action === "checkout") {
    const url = new URL(data.checkoutUrl);
    if (url.origin !== "https://rzp.io" || url.username || url.password) throw new Error("Unverified checkout URL.");
  }
  return data;
}
