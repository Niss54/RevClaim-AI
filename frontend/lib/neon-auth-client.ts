export interface NeonSessionUser {
  id: string;
  email: string;
  name: string;
  image?: string | null;
  orgId?: string;
}

export interface NeonSessionState {
  authenticated: boolean;
  user: NeonSessionUser | null;
  orgId: string | null;
  accessToken: string | null;
}

const listeners = new Set<(state: NeonSessionState) => void>();

export function notifyNeonAuthListeners(state: NeonSessionState): void {
  for (const listener of listeners) {
    try {
      listener(state);
    } catch {
      // Ignore subscriber errors.
    }
  }
}

export function subscribeNeonAuth(listener: (state: NeonSessionState) => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export async function getNeonSession(): Promise<NeonSessionState> {
  if (typeof window === "undefined") {
    return { authenticated: false, user: null, orgId: null, accessToken: null };
  }
  try {
    const res = await fetch("/api/auth/session", {
      method: "GET",
      credentials: "include",
      cache: "no-store",
    });
    if (!res.ok) {
      return { authenticated: false, user: null, orgId: null, accessToken: null };
    }
    const data = (await res.json()) as NeonSessionState;
    return data?.authenticated && data.user
      ? data
      : { authenticated: false, user: null, orgId: null, accessToken: null };
  } catch {
    return { authenticated: false, user: null, orgId: null, accessToken: null };
  }
}

export async function signInWithNeonEmail(email: string, password: string): Promise<NeonSessionState> {
  const res = await fetch("/api/auth/sign-in/email", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email.trim(), password }),
  });
  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(payload?.message || payload?.error || "Invalid email or password.");
  }
  const state = await getNeonSession();
  notifyNeonAuthListeners(state);
  return state;
}

export async function signUpWithNeonEmail(
  name: string,
  email: string,
  password: string
): Promise<NeonSessionState> {
  const res = await fetch("/api/auth/sign-up/email", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: name.trim() || email.split("@")[0],
      email: email.trim(),
      password,
    }),
  });
  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(payload?.message || payload?.error || "Account registration failed.");
  }
  const state = await getNeonSession();
  notifyNeonAuthListeners(state);
  return state;
}

export async function signInWithNeonSocial(
  provider: "google" | "github",
  callbackPath = "/auth/callback"
): Promise<{ url?: string }> {
  const callbackURL =
    typeof window !== "undefined" ? `${window.location.origin}${callbackPath}` : callbackPath;
  const res = await fetch("/api/auth/sign-in/social", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider, callbackURL }),
  });
  const payload = (await res.json().catch(() => ({}))) as { url?: string; message?: string; error?: string };
  if (!res.ok) {
    throw new Error(payload?.message || payload?.error || `Failed to start ${provider} sign-in.`);
  }
  if (payload?.url && typeof window !== "undefined") {
    window.location.assign(payload.url);
  }
  return payload;
}

export async function signOutNeon(): Promise<void> {
  try {
    await fetch("/api/auth/session", {
      method: "DELETE",
      credentials: "include",
    });
  } catch {
    // Best-effort server logout.
  }
  notifyNeonAuthListeners({ authenticated: false, user: null, orgId: null, accessToken: null });
}
