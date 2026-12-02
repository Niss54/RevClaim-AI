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

  const capabilities = {
    supabaseConfigured: Boolean(process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY),
    backendConfigured: Boolean(process.env.NEXT_PUBLIC_BACKEND_URL || process.env.BACKEND_URL),
    razorpayWebhookConfigured: Boolean(process.env.RAZORPAY_WEBHOOK_SECRET),
    livekitConfigured: Boolean(process.env.NEXT_PUBLIC_LIVEKIT_URL),
  };

  return NextResponse.json(
    {
      status: "ok",
      service: "revclaim-frontend",
      capabilities,
      timestamp: new Date().toISOString(),
    },
    { status: 200 }
  );
}
