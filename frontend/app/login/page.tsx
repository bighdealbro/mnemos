"use client";

import React, { useState } from "react";
import { useAuth } from "@/hooks/useAuth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/primitives";

export default function LoginPage() {
  const {
    supabaseEnabled,
    signInWithPassword,
    signUpWithPassword,
    signInWithGoogle,
    signInDev,
  } = useAuth();

  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("scholar@mnemos.local");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("Scholar");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      if (supabaseEnabled) {
        if (mode === "signin") {
          await signInWithPassword(email, password);
        } else {
          await signUpWithPassword(email, password, displayName);
          setNotice("Account created. Check your inbox if email confirmation is enabled.");
        }
      } else {
        await signInDev(email, displayName);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#fafafa] px-4">
      <div className="w-full max-w-sm rounded-lg border border-[#e5e5e5] bg-white p-8 space-y-6">
        <div className="space-y-1.5">
          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full bg-[#171717]" />
            <span className="text-lg font-semibold tracking-tight text-[#171717]">
              mnemos
            </span>
          </div>
          <p className="text-xs text-[#737373]">
            Your personal network of knowledge. Sign in to access your documents, conversations,
            and knowledge graph.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          {(!supabaseEnabled || mode === "signup") && (
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#525252]">Display name</label>
              <Input
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Ada Lovelace"
                required
              />
            </div>
          )}

          <div className="space-y-1">
            <label className="text-xs font-medium text-[#525252]">Email</label>
            <Input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
            />
          </div>

          {supabaseEnabled && (
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#525252]">Password</label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
              />
            </div>
          )}

          {error && <p className="text-xs text-red-600">{error}</p>}
          {notice && <p className="text-xs text-[#2563eb]">{notice}</p>}

          <Button type="submit" disabled={submitting} className="w-full" size="lg">
            {submitting
              ? "Entering workspace..."
              : supabaseEnabled
                ? mode === "signin"
                  ? "Sign in"
                  : "Create account"
                : "Continue to local workspace"}
          </Button>
        </form>

        {supabaseEnabled ? (
          <div className="space-y-3 pt-2 border-t border-[#e5e5e5]">
            <Button
              type="button"
              variant="secondary"
              className="w-full"
              onClick={() => signInWithGoogle().catch((err) => setError(err.message))}
            >
              Continue with Google
            </Button>
            <div className="text-center text-xs text-[#737373]">
              {mode === "signin" ? "New to Mnemos? " : "Already have an account? "}
              <button
                type="button"
                className="font-medium text-[#171717] underline"
                onClick={() => setMode(mode === "signin" ? "signup" : "signin")}
              >
                {mode === "signin" ? "Create an account" : "Sign in"}
              </button>
            </div>
            {process.env.NEXT_PUBLIC_ALLOW_DEV_AUTH === "true" && (
              <div className="text-center pt-1">
                <button
                  type="button"
                  className="text-[11px] text-[#737373] hover:text-[#171717] underline"
                  onClick={() =>
                    signInDev(email || "scholar@mnemos.local", displayName || "Scholar").catch(
                      (err) => setError(err.message)
                    )
                  }
                >
                  Or continue with local dev session
                </button>
              </div>
            )}
          </div>
        ) : (
          <div className="rounded-md border border-[#e5e5e5] bg-[#fafafa] p-3 text-[11px] leading-relaxed text-[#737373]">
            Running in local development auth mode. Configure{" "}
            <code className="text-[#171717]">NEXT_PUBLIC_SUPABASE_URL</code> and{" "}
            <code className="text-[#171717]">NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY</code> to
            enable Supabase Auth &amp; Google OAuth.
          </div>
        )}
      </div>
    </div>
  );
}
