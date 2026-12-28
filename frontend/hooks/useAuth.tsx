"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { api, getStoredToken, setStoredToken } from "@/lib/api";
import { getSupabaseClient, isSupabaseConfigured } from "@/lib/supabase";
import type { Profile } from "@/types";

interface AuthContextValue {
  user: Profile | null;
  loading: boolean;
  supabaseEnabled: boolean;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  signUpWithPassword: (email: string, password: string, displayName: string) => Promise<void>;
  signInWithGoogle: () => Promise<void>;
  signInDev: (email: string, displayName: string) => Promise<void>;
  signOut: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();
  const supabaseEnabled = isSupabaseConfigured();

  const refreshProfile = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      return;
    }
    try {
      const profile = await api.getProfile(token);
      setUser(profile);
    } catch {
      setStoredToken(null);
      setUser(null);
    }
  }, []);

  useEffect(() => {
    let active = true;

    async function hydrate() {
      const supabase = getSupabaseClient();
      if (supabase) {
        const { data } = await supabase.auth.getSession();
        if (data.session?.access_token) {
          setStoredToken(data.session.access_token);
        }
      }
      if (active) {
        await refreshProfile();
        setLoading(false);
      }
    }

    hydrate();

    const supabase = getSupabaseClient();
    const subscription = supabase?.auth.onAuthStateChange((_event, session) => {
      if (session?.access_token) {
        setStoredToken(session.access_token);
        refreshProfile();
      } else if (!getStoredToken()) {
        setUser(null);
      }
    });

    return () => {
      active = false;
      subscription?.data.subscription.unsubscribe();
    };
  }, [refreshProfile]);

  const signInWithPassword = async (email: string, password: string) => {
    const supabase = getSupabaseClient();
    if (!supabase) {
      throw new Error("Supabase is not configured. Use local dev sign-in.");
    }
    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error || !data.session) {
      throw new Error(error?.message || "Sign-in failed.");
    }
    setStoredToken(data.session.access_token);
    await refreshProfile();
    router.push("/workspace");
  };

  const signUpWithPassword = async (
    email: string,
    password: string,
    displayName: string
  ) => {
    const supabase = getSupabaseClient();
    if (!supabase) {
      throw new Error("Supabase is not configured. Use local dev sign-in.");
    }
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: { data: { display_name: displayName } },
    });
    if (error) {
      throw new Error(error.message);
    }
    if (data.session?.access_token) {
      setStoredToken(data.session.access_token);
      await refreshProfile();
      router.push("/workspace");
    }
  };

  const signInWithGoogle = async () => {
    const supabase = getSupabaseClient();
    if (!supabase) {
      throw new Error("Supabase OAuth is not configured.");
    }
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${window.location.origin}/workspace` },
    });
    if (error) throw new Error(error.message);
  };

  const signInDev = async (email: string, displayName: string) => {
    const res = await api.createDevSession(email, displayName);
    setStoredToken(res.access_token);
    setUser(res.profile);
    router.push("/workspace");
  };

  const signOut = async () => {
    const supabase = getSupabaseClient();
    if (supabase) {
      await supabase.auth.signOut();
    }
    setStoredToken(null);
    setUser(null);
    router.push("/login");
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        supabaseEnabled,
        signInWithPassword,
        signUpWithPassword,
        signInWithGoogle,
        signInDev,
        signOut,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
