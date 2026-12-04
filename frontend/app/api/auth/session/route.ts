import { NextRequest, NextResponse } from "next/server";
import {
  getNeonAuthBaseUrl,
  isLocalHttpOrigin,
  restoreSecureCookiePrefix,
  rewriteSetCookieForOrigin,
  verifyNeonAuthRequest,
} from "@/lib/neon-auth-server";
import { bootstrapUserWorkspace, isNeonDatabaseConfigured } from "@/lib/neon-db";

export async function GET(req: NextRequest) {
  const verified = await verifyNeonAuthRequest(req);
  if (!verified) {
    return NextResponse.json(
      { authenticated: false, user: null, orgId: null, accessToken: null },
      { status: 200 }
    );
  }

  let orgId = verified.userId;
  let displayName = verified.name || verified.email?.split("@")[0] || "Owner";
  if (isNeonDatabaseConfigured()) {
    try {
      const ws = await bootstrapUserWorkspace({
        userId: verified.userId,
        email: verified.email,
        name: verified.name,
        avatarUrl: verified.avatarUrl,
      });
      orgId = ws.orgId;
      displayName = ws.fullName || displayName;
    } catch {
      // Fall back to userId org if DB temporarily unavailable.
    }
  }

  return NextResponse.json(
    {
      authenticated: true,
      orgId,
      accessToken: verified.token || null,
      user: {
        id: verified.userId,
        email: verified.email || "",
        name: displayName,
        image: verified.avatarUrl,
        orgId,
      },
    },
    { status: 200 }
  );
}

export async function DELETE(req: NextRequest) {
  const baseUrl = getNeonAuthBaseUrl();
  const localHttp = isLocalHttpOrigin(req.url);
  const rawCookie = req.headers.get("cookie") || "";
  const normalizedCookie = restoreSecureCookiePrefix(rawCookie, localHttp);

  const resHeaders = new Headers();
  if (baseUrl && normalizedCookie) {
    try {
      const upstream = await fetch(`${baseUrl}/sign-out`, {
        method: "POST",
        headers: {
          cookie: normalizedCookie,
          "content-type": "application/json",
        },
        body: "{}",
        cache: "no-store",
        signal: AbortSignal.timeout(5000),
      });
      const setCookie = upstream.headers.get("set-cookie");
      if (setCookie) {
        resHeaders.append("set-cookie", rewriteSetCookieForOrigin(setCookie, localHttp));
      }
    } catch {
      // Proceed with local cookie clearing.
    }
  }

  for (const name of [
    "neon-auth.session_token",
    "neon-auth.session_data",
    "__Secure-neon-auth.session_token",
    "__Secure-neon-auth.session_data",
    "better-auth.session_token",
    "better-auth.session_data",
    "__Secure-better-auth.session_token",
    "__Secure-better-auth.session_data",
  ]) {
    resHeaders.append("set-cookie", `${name}=; Path=/; Max-Age=0; SameSite=Lax`);
  }

  return NextResponse.json({ signedOut: true }, { status: 200, headers: resHeaders });
}
