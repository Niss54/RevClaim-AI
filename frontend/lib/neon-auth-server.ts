import { createRemoteJWKSet, jwtVerify } from "jose";

export interface VerifiedNeonUser {
  userId: string;
  email: string | null;
  name: string | null;
  avatarUrl: string | null;
  token: string;
}

const jwksCache = new Map<string, ReturnType<typeof createRemoteJWKSet>>();

export function isLocalHttpOrigin(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl);
    return parsed.protocol === "http:" && (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1");
  } catch {
    return false;
  }
}

export function restoreSecureCookiePrefix(rawCookieHeader: string, localHttp: boolean): string {
  if (!localHttp || !rawCookieHeader) return rawCookieHeader;
  return rawCookieHeader.replace(/\b(?<!__Secure-)(neon-auth|better-auth)\./g, "__Secure-$1.");
}

export function rewriteSetCookieForOrigin(rawCookie: string, localHttp: boolean): string {
  let updated = rawCookie.replace(/;\s*Domain=[^;]+/gi, "");
  if (localHttp) {
    updated = updated
      .replace(/;\s*Secure\b/gi, "")
      .replace(/;\s*Partitioned\b/gi, "")
      .replace(/__Secure-/g, "");
    updated = updated.replace(/;\s*SameSite=None/gi, "; SameSite=Lax");
  }
  return updated;
}

export function getNeonAuthBaseUrl(): string {
  return (process.env.NEON_AUTH_BASE_URL || process.env.NEXT_PUBLIC_NEON_AUTH_URL || "").replace(/\/$/, "");
}

export function getNeonAuthJwksUrl(): string {
  const explicit = process.env.NEON_AUTH_JWKS_URL || process.env.VOICE_JWKS_URL || "";
  if (explicit) return explicit;
  const base = getNeonAuthBaseUrl();
  return base ? `${base}/.well-known/jwks.json` : "";
}

function getJwks(url: string) {
  let cached = jwksCache.get(url);
  if (!cached) {
    cached = createRemoteJWKSet(new URL(url));
    jwksCache.set(url, cached);
  }
  return cached;
}

export async function verifyNeonJwtToken(token: string): Promise<VerifiedNeonUser | null> {
  const jwksUrl = getNeonAuthJwksUrl();
  if (!jwksUrl || !token || token.split(".").length !== 3) {
    return null;
  }
  try {
    const { payload } = await jwtVerify(token, getJwks(jwksUrl), {
      clockTolerance: 60,
    });
    const sub = typeof payload.sub === "string" ? payload.sub : "";
    if (!sub) return null;
    return {
      userId: sub,
      email: typeof payload.email === "string" ? payload.email : null,
      name: typeof payload.name === "string" ? payload.name : null,
      avatarUrl: typeof payload.image === "string" ? payload.image : null,
      token,
    };
  } catch {
    return null;
  }
}

export async function fetchWithRetry(url: string, init: RequestInit): Promise<Response> {
  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      return await fetch(url, init);
    } catch (err) {
      if (attempt === 1) throw err;
      await new Promise((r) => setTimeout(r, 350));
    }
  }
  throw new Error("Unreachable retry loop");
}

export async function verifyNeonCookieSession(cookieHeader: string): Promise<VerifiedNeonUser | null> {
  const base = getNeonAuthBaseUrl();
  if (!base || !cookieHeader) return null;
  try {
    const sessionRes = await fetchWithRetry(`${base}/get-session`, {
      method: "GET",
      headers: { cookie: cookieHeader, accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!sessionRes.ok) return null;
    const sessionData = (await sessionRes.json()) as {
      user?: { id?: string; email?: string; name?: string; image?: string };
    } | null;
    if (!sessionData?.user?.id) return null;

    let jwtToken = "";
    try {
      const tokenRes = await fetchWithRetry(`${base}/token`, {
        method: "GET",
        headers: { cookie: cookieHeader, accept: "application/json" },
        cache: "no-store",
        signal: AbortSignal.timeout(5000),
      });
      if (tokenRes.ok) {
        const tokenJson = (await tokenRes.json()) as { token?: string };
        if (typeof tokenJson?.token === "string") {
          jwtToken = tokenJson.token;
        }
      }
    } catch {
      // Fallback without JWT if /token fails while session cookie verified user.
    }

    return {
      userId: sessionData.user.id,
      email: sessionData.user.email || null,
      name: sessionData.user.name || null,
      avatarUrl: sessionData.user.image || null,
      token: jwtToken,
    };
  } catch {
    return null;
  }
}

export async function verifyNeonAuthRequest(req: Request): Promise<VerifiedNeonUser | null> {
  const authHeader = req.headers.get("authorization") || "";
  if (authHeader.startsWith("Bearer ")) {
    const token = authHeader.slice(7).trim();
    if (token) {
      const jwtUser = await verifyNeonJwtToken(token);
      if (jwtUser) return jwtUser;
    }
  }

  const rawCookie = req.headers.get("cookie") || "";
  if (rawCookie) {
    const normalized = restoreSecureCookiePrefix(rawCookie, isLocalHttpOrigin(req.url));
    return verifyNeonCookieSession(normalized);
  }
  return null;
}
