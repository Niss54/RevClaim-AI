"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getNeonSession, notifyNeonAuthListeners } from "@/lib/neon-auth-client";
import { getSupabase } from "@/lib/supabase";

export default function AuthCallbackPage() {
  const router = useRouter();
  const [status, setStatus] = useState("Finalizing workspace session...");

  useEffect(() => {
    let cancelled = false;
    async function finalize() {
      const neon = await getNeonSession();
      if (neon.authenticated && neon.user) {
        notifyNeonAuthListeners(neon);
        if (!cancelled) {
          setStatus("Workspace verified. Redirecting to cockpit...");
          router.replace("/app");
        }
        return;
      }

      const sb = getSupabase();
      if (sb) {
        await sb.auth.getSession().catch(() => {});
      }
      if (!cancelled) {
        router.replace("/app");
      }
    }
    finalize();
    return () => {
      cancelled = true;
    };
  }, [router]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#060913] text-white p-6">
      <div className="max-w-sm w-full rounded-2xl border border-white/10 bg-[#0d1424] p-6 text-center shadow-2xl">
        <div className="w-10 h-10 rounded-full border-2 border-sky-400 border-t-transparent animate-spin mx-auto mb-4" />
        <h1 className="text-sm font-bold tracking-tight">RevClaim AI Auth</h1>
        <p className="text-xs text-slate-400 mt-1">{status}</p>
      </div>
    </div>
  );
}
