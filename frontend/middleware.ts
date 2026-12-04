import { NextResponse, type NextRequest } from "next/server";

const RETIRED_UNAUTHENTICATED_PREFIXES = [
  "/api/calls",
  "/api/escalations",
  "/api/ptp-audit",
  "/api/gnani/",
];

export function middleware(req: NextRequest) {
  const pathname = req.nextUrl.pathname;
  if (
    RETIRED_UNAUTHENTICATED_PREFIXES.some(
      (prefix) => pathname === prefix || pathname.startsWith(prefix)
    )
  ) {
    return NextResponse.json(
      { error: "Legacy unauthenticated endpoint disabled; use authenticated v1/voice API routes." },
      { status: 503 }
    );
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/api/:path*"],
};
