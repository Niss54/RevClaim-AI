import { NextRequest, NextResponse } from "next/server";

export async function GET(req: NextRequest) {
  const readyCheck = req.nextUrl.searchParams.get("ready") === "1";

  if (!readyCheck) {
    return NextResponse.json(
      {
        status: "ok",
        service: "revclaim-frontend",
        timestamp: new Date().toISOString(),
      },
      { status: 200 }
    );
  }

  const backend = process.env.VOICE_BACKEND_URL || process.env.BACKEND_URL || process.env.NEXT_PUBLIC_BACKEND_URL;
  let backendReachable = false;
  if (backend) {
    try {
      backendReachable = (await fetch(new URL("/health", backend), {
        cache: "no-store", redirect: "error", signal: AbortSignal.timeout(2000),
      })).ok;
    } catch { /* Report unavailable without exposing upstream details. */ }
  }
  const capabilities = {
    supabaseConfigured: Boolean(process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY),
    neonDatabaseConfigured: Boolean(process.env.DATABASE_URL),
    neonAuthConfigured: Boolean(process.env.NEON_AUTH_BASE_URL || process.env.NEXT_PUBLIC_NEON_AUTH_URL),
    neonStorageConfigured: Boolean(process.env.AWS_ENDPOINT_URL_S3 && process.env.AWS_ACCESS_KEY_ID && process.env.AWS_SECRET_ACCESS_KEY),
    backendConfigured: Boolean(backend),
    backendReachable,
    internalKeyConfigured: Boolean(process.env.VOICE_INTERNAL_API_KEY),
    razorpayWebhookConfigured: Boolean(process.env.RAZORPAY_WEBHOOK_SECRET),
    livekitConfigured: Boolean(process.env.NEXT_PUBLIC_LIVEKIT_URL),
  };

  const dbReady = capabilities.neonDatabaseConfigured || capabilities.supabaseConfigured;
  const ready = backendReachable && dbReady && capabilities.internalKeyConfigured && capabilities.razorpayWebhookConfigured;
  return NextResponse.json(
    {
      status: ready ? "ok" : "unavailable",
      service: "revclaim-frontend",
      capabilities,
      timestamp: new Date().toISOString(),
    },
    { status: ready ? 200 : 503 }
  );
}
