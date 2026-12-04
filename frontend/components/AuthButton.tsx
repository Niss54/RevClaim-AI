"use client";

import React, { useEffect, useState } from "react";
import {
  getNeonSession,
  NeonSessionUser,
  signOutNeon,
  subscribeNeonAuth,
} from "@/lib/neon-auth-client";
import { AuthModal } from "@/components/AuthModal";
import { LogOut, LogIn } from "lucide-react";

export function AuthButton() {
  const [user, setUser] = useState<NeonSessionUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);

  useEffect(() => {
    let active = true;
    getNeonSession().then((state) => {
      if (!active) return;
      setUser(state.authenticated ? state.user : null);
      setLoading(false);
    });
    const unsub = subscribeNeonAuth((state) => {
      setUser(state.authenticated ? state.user : null);
      setLoading(false);
    });
    return () => {
      active = false;
      unsub();
    };
  }, []);

  if (loading) {
    return (
      <div className="h-9 w-28 animate-pulse rounded-xl bg-slate-200/70 dark:bg-slate-800/70" />
    );
  }

  if (user) {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#18181c] px-3 py-1.5 shadow-xs">
        <div className="w-6 h-6 rounded-full bg-sky-600 text-white text-[10px] font-bold flex items-center justify-center">
          {(user.name || user.email || "U").slice(0, 2).toUpperCase()}
        </div>
        <div className="hidden sm:flex flex-col text-left">
          <span className="text-xs font-bold text-slate-900 dark:text-white leading-none">
            {user.name}
          </span>
          <span className="text-[10px] text-slate-500 dark:text-slate-400">{user.email}</span>
        </div>
        <button
          type="button"
          onClick={() => signOutNeon()}
          className="ml-1 inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-500 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 transition"
          title="Sign Out"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span className="hidden md:inline">Sign Out</span>
        </button>
      </div>
    );
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setModalOpen(true)}
        className="inline-flex items-center gap-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white px-3.5 py-2 text-xs font-bold shadow-xs transition"
      >
        <LogIn className="w-3.5 h-3.5" />
        <span>Sign In</span>
      </button>
      <AuthModal isOpen={modalOpen} onClose={() => setModalOpen(false)} />
    </>
  );
}
