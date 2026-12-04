import { NextRequest, NextResponse } from "next/server";
import {
  fetchWithRetry,
  getNeonAuthBaseUrl,
  isLocalHttpOrigin,
  restoreSecureCookiePrefix,
  rewriteSetCookieForOrigin,
} from "@/lib/neon-auth-server";
import { bootstrapUserWorkspace, isNeonDatabaseConfigured } from "@/lib/neon-db";

const ALLOWED_PUBLIC_AUTH_PREFIXES = [
  "sign-in/",
  "sign-up/",
  "sign-out",
  "get-session",
  "token",
  "callback/",
  "error",
  "verify-email",
  "send-verification-email",
  "request-password-reset",
  "reset-password",
  "change-password",
  "list-sessions",
  "revoke-session",
  "revoke-sessions",
  "ok",
  ".well-known/jwks.json",
];

function isAllowedAuthPath(joined: string): boolean {
  const normalized = joined.replace(/^\/+/, "");
  return ALLOWED_PUBLIC_AUTH_PREFIXES.some(
    (prefix) => normalized === prefix.replace(/\/$/, "") || normalized.startsWith(prefix)
  );
}

async function proxyAuthRequest(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const baseUrl = getNeonAuthBaseUrl();
  if (!baseUrl) {
    return NextResponse.json({ error: "Neon Auth is not configured." }, { status: 503 });
  }

  const { path } = await context.params;
  const subPath = (path || []).join("/");
  if (!isAllowedAuthPath(subPath)) {
    return NextResponse.json({ error: "Auth endpoint not allowed." }, { status: 403 });
  }

  const targetUrl = new URL(`${baseUrl}/${subPath}`);
  req.nextUrl.searchParams.forEach((value, key) => {
    targetUrl.searchParams.set(key, value);
  });

  const localHttp = isLocalHttpOrigin(req.url);
  const outboundHeaders = new Headers();
  const contentType = req.headers.get("content-type");
  if (contentType) outboundHeaders.set("content-type", contentType);
  const accept = req.headers.get("accept");
  if (accept) outboundHeaders.set("accept", accept);
  const origin = req.headers.get("origin") || req.nextUrl.origin;
  outboundHeaders.set("origin", origin);
  const auth = req.headers.get("authorization");
  if (auth) outboundHeaders.set("authorization", auth);

  const inboundCookie = req.headers.get("cookie") || "";
  if (inboundCookie) {
    outboundHeaders.set("cookie", restoreSecureCookiePrefix(inboundCookie, localHttp));
  }

  const method = req.method.toUpperCase();
  const body = method === "GET" || method === "HEAD" ? undefined : await req.arrayBuffer();

  let upstreamRes: Response;
  try {
    upstreamRes = await fetchWithRetry(targetUrl.toString(), {
      method,
      headers: outboundHeaders,
      body,
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(12_000),
    });
  } catch {
    return NextResponse.json(
      { error: "Authentication provider temporarily unreachable. Please retry." },
      { status: 503 }
    );
  }

  const responseHeaders = new Headers();
  const upstreamType = upstreamRes.headers.get("content-type");
  if (upstreamType) responseHeaders.set("content-type", upstreamType);
  const location = upstreamRes.headers.get("location");
  if (location) responseHeaders.set("location", location);
  const setAuthJwt = upstreamRes.headers.get("set-auth-jwt");
  if (setAuthJwt) responseHeaders.set("set-auth-jwt", setAuthJwt);

  const getSetCookie = (upstreamRes.headers as unknown as { getSetCookie?: () => string[] }).getSetCookie;
  const setCookies = typeof getSetCookie === "function" ? getSetCookie.call(upstreamRes.headers) : [];
  for (const cookieStr of setCookies) {
    responseHeaders.append("set-cookie", rewriteSetCookieForOrigin(cookieStr, localHttp));
  }
  if (setCookies.length === 0) {
    const fallbackSetCookie = upstreamRes.headers.get("set-cookie");
    if (fallbackSetCookie) {
      responseHeaders.append("set-cookie", rewriteSetCookieForOrigin(fallbackSetCookie, localHttp));
    }
  }

  const rawBody = await upstreamRes.text();
  if (upstreamRes.ok && upstreamType?.includes("application/json") && isNeonDatabaseConfigured()) {
    try {
      const parsed = JSON.parse(rawBody) as {
        user?: { id?: string; email?: string; name?: string; image?: string };
      } | null;
      if (parsed?.user?.id) {
        await bootstrapUserWorkspace({
          userId: parsed.user.id,
          email: parsed.user.email || null,
          name: parsed.user.name || null,
          avatarUrl: parsed.user.image || null,
        }).catch(() => {});
      }
    } catch {
      // Non-fatal workspace sync.
    }
  }

  return new NextResponse(rawBody, {
    status: upstreamRes.status,
    headers: responseHeaders,
  });
}

export const GET = proxyAuthRequest;
export const POST = proxyAuthRequest;
export const PATCH = proxyAuthRequest;
export const DELETE = proxyAuthRequest;
