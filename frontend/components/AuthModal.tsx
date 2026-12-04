"use client";

import React, { useState } from "react";
import {
  NeonSessionState,
  signInWithNeonEmail,
  signInWithNeonSocial,
  signUpWithNeonEmail,
} from "@/lib/neon-auth-client";
import { X, Loader2, ArrowRight, Mail, Lock, User } from "lucide-react";
import { toast } from "sonner";

interface AuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  onDemoLogin?: () => void;
  onNeonLogin?: (session: NeonSessionState) => void;
}

export function AuthModal({ isOpen, onClose, onDemoLogin, onNeonLogin }: AuthModalProps) {
  const [authTab, setAuthTab] = useState<"signin" | "signup">("signin");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loadingProvider, setLoadingProvider] = useState<
    "email" | "github" | "google" | "demo" | null
  >(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleDemoMode = () => {
    setLoadingProvider("demo");
    setTimeout(() => {
      if (onDemoLogin) {
        onDemoLogin();
      } else {
        toast.success("Signed in as Nishant Maurya (Founder Profile)");
      }
      setLoadingProvider(null);
      onClose();
    }, 200);
  };

  const handleEmailAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setErrorMsg("Please enter your email address and password.");
      return;
    }
    setLoadingProvider("email");
    setErrorMsg(null);
    try {
      const state =
        authTab === "signin"
          ? await signInWithNeonEmail(email, password)
          : await signUpWithNeonEmail(fullName, email, password);
      if (!state.authenticated || !state.user) {
        throw new Error("Signed in, but workspace session could not be initialized.");
      }
      onNeonLogin?.(state);
      toast.success(
        authTab === "signin"
          ? `Signed in as ${state.user.name} (Neon Workspace)`
          : `Workspace created for ${state.user.name}`
      );
      onClose();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoadingProvider(null);
    }
  };

  const handleOAuthSignIn = async (provider: "github" | "google") => {
    setLoadingProvider(provider);
    setErrorMsg(null);

    try {
      await signInWithNeonSocial(provider, "/auth/callback");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "OAuth initiation failed";
      setErrorMsg(msg);
      setLoadingProvider(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-md animate-in fade-in duration-200">
      <div className="clay-card relative w-full max-w-md overflow-hidden border border-slate-200 bg-white p-6 shadow-2xl dark:border-white/10 dark:bg-[#18181c]">
        {/* Close Button */}
        <button
          onClick={onClose}
          className="absolute top-4 right-4 p-1.5 text-slate-400 hover:text-slate-700 dark:hover:text-white rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800 transition"
        >
          <X className="w-5 h-5" />
        </button>

        {/* Modal Header */}
        <div className="text-center mb-4">
          <div className="w-12 h-12 rounded-2xl overflow-hidden mx-auto mb-2.5 shadow-md ring-2 ring-sky-500/30 bg-white dark:bg-[#111c30] p-0.5">
            <img
              src="/logo2.png"
              alt="RevClaim AI"
              className="w-full h-full object-cover rounded-[14px]"
            />
          </div>
          <h3 className="text-lg font-black text-slate-900 dark:text-white tracking-tight">
            Sign In to RevClaim AI
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Access delinquent accounts, live voice recovery calls, and Razorpay settlements.
          </p>
        </div>

        {errorMsg && (
          <div className="mb-3 p-3 rounded-xl bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800/80 text-rose-700 dark:text-rose-300 text-xs">
            {errorMsg}
          </div>
        )}

        <div className="space-y-3">
          {/* Neon Auth Email + Password Sign-In / Sign-Up */}
          <div className="rounded-2xl border border-slate-200 dark:border-white/10 p-3.5 bg-slate-50/70 dark:bg-[#101828]">
            <div className="flex gap-1.5 mb-3 bg-white dark:bg-[#18181c] p-1 rounded-xl border border-slate-200 dark:border-white/10">
              <button
                type="button"
                onClick={() => {
                  setAuthTab("signin");
                  setErrorMsg(null);
                }}
                className={`flex-1 py-1.5 text-xs font-bold rounded-lg transition ${
                  authTab === "signin"
                    ? "bg-slate-900 text-white dark:bg-sky-600"
                    : "text-slate-500 hover:text-slate-800 dark:text-slate-400"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setAuthTab("signup");
                  setErrorMsg(null);
                }}
                className={`flex-1 py-1.5 text-xs font-bold rounded-lg transition ${
                  authTab === "signup"
                    ? "bg-slate-900 text-white dark:bg-sky-600"
                    : "text-slate-500 hover:text-slate-800 dark:text-slate-400"
                }`}
              >
                Create Account
              </button>
            </div>

            <form onSubmit={handleEmailAuth} className="space-y-2.5">
              {authTab === "signup" && (
                <div className="relative">
                  <User className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Full Name / Business Name"
                    className="w-full pl-8 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#18181c] text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-sky-500"
                  />
                </div>
              )}
              <div className="relative">
                <Mail className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="founder@company.com"
                  className="w-full pl-8 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#18181c] text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-sky-500"
                />
              </div>
              <div className="relative">
                <Lock className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Password (min. 8 characters)"
                  className="w-full pl-8 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#18181c] text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-sky-500"
                />
              </div>
              <button
                type="submit"
                disabled={loadingProvider !== null}
                className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold text-xs shadow-sm transition active:scale-[0.98] disabled:opacity-60"
              >
                {loadingProvider === "email" && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>
                  {authTab === "signin" ? "Sign In with Neon Auth" : "Create Workspace Account"}
                </span>
              </button>
            </form>
          </div>

          {/* Explore Live Demo (1-Click Access) */}
          <button
            type="button"
            onClick={handleDemoMode}
            disabled={loadingProvider !== null}
            className="group relative w-full flex items-center justify-between p-3 rounded-2xl bg-gradient-to-r from-emerald-600 to-teal-700 hover:from-emerald-500 hover:to-teal-600 text-white shadow-md hover:shadow-lg transition-all duration-200 active:scale-[0.98] text-left border border-emerald-400/30"
          >
            <div className="flex items-center gap-3">
              <div className="size-8 rounded-xl bg-white/20 flex items-center justify-center text-white shrink-0 font-black text-xs shadow-xs">
                {loadingProvider === "demo" ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  "NM"
                )}
              </div>
              <div className="flex flex-col">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-black tracking-wide text-white">
                    Explore Interactive Sandbox
                  </span>
                </div>
                <span className="text-[10px] text-emerald-100/90 font-medium">
                  Preview Cockpit with Sample Accounts
                </span>
              </div>
            </div>
            <ArrowRight className="size-4 text-emerald-200 group-hover:translate-x-1 transition-transform shrink-0" />
          </button>

          {/* Divider */}
          <div className="relative my-2">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-slate-200 dark:border-slate-800" />
            </div>
            <div className="relative flex justify-center text-[10px] uppercase font-bold">
              <span className="bg-white dark:bg-[#18181c] px-2.5 text-slate-400">
                or continue with oauth
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            {/* Google OAuth Button */}
            <button
              type="button"
              onClick={() => handleOAuthSignIn("google")}
              disabled={loadingProvider !== null}
              className="flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-white hover:bg-slate-50 text-slate-800 font-bold text-xs border border-slate-200 dark:bg-[#111c30] dark:hover:bg-[#16243d] dark:text-white dark:border-white/10 transition active:scale-95 disabled:opacity-60 shadow-xs"
            >
              {loadingProvider === "google" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-sky-500" />
              ) : (
                <svg className="w-3.5 h-3.5" viewBox="0 0 24 24">
                  <path
                    fill="#EA4335"
                    d="M12 5c1.6 0 3 .6 4.1 1.7l3.1-3.1C17.3 1.8 14.8 1 12 1 7.5 1 3.7 3.6 1.9 7.3l3.7 2.9C6.5 7.4 9 5 12 5z"
                  />
                  <path
                    fill="#4285F4"
                    d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.6h6.5c-.3 1.5-1.1 2.8-2.4 3.7l3.7 2.9c2.2-2 3.7-5 3.7-8.9z"
                  />
                  <path
                    fill="#FBBC05"
                    d="M5.6 14.8c-.2-.7-.4-1.5-.4-2.3 0-.8.1-1.6.4-2.3L1.9 7.3C.7 9.7 0 12.4 0 15.3c0 2.9.7 5.6 1.9 8l3.7-2.9z"
                  />
                  <path
                    fill="#34A853"
                    d="M12 23.5c3.2 0 6-1.1 8-3l-3.7-2.9c-1.1.7-2.5 1.2-4.3 1.2-3 0-5.5-2-6.4-4.8L1.9 17C3.7 20.7 7.5 23.5 12 23.5z"
                  />
                </svg>
              )}
              <span>Google</span>
            </button>

            {/* GitHub OAuth Button */}
            <button
              type="button"
              onClick={() => handleOAuthSignIn("github")}
              disabled={loadingProvider !== null}
              className="flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs border border-slate-700 dark:bg-[#25252c] dark:hover:bg-[#2f2f38] dark:border-white/10 transition active:scale-95 disabled:opacity-60 shadow-xs"
            >
              {loadingProvider === "github" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-emerald-400" />
              ) : (
                <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24">
                  <path d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0024 12c0-6.63-5.37-12-12-12z" />
                </svg>
              )}
              <span>GitHub</span>
            </button>
          </div>
        </div>

        <div className="mt-4 text-center text-[10px] text-slate-400 dark:text-slate-500 font-mono">
          Secured with Neon Auth &amp; PostgreSQL 18 &bull; Row-Level Security (RLS)
        </div>
      </div>
    </div>
  );
}
