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
    backendConfigured: Boolean(backend),
    backendReachable,
    internalKeyConfigured: Boolean(process.env.VOICE_INTERNAL_API_KEY),
    razorpayWebhookConfigured: Boolean(process.env.RAZORPAY_WEBHOOK_SECRET),
    livekitConfigured: Boolean(process.env.NEXT_PUBLIC_LIVEKIT_URL),
  };

  const ready = backendReachable && capabilities.supabaseConfigured && capabilities.internalKeyConfigured && capabilities.razorpayWebhookConfigured;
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
