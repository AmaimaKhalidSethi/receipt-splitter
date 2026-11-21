import type { Session } from "@supabase/supabase-js";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { getSupabase } from "../lib/supabase";

export type AuthStatus = "loading" | "signedOut" | "signedIn" | "unconfigured";
interface AuthValue {
  status: AuthStatus;
  email: string | null;
  signIn: (email: string, password: string) => Promise<string | null>;
  signUp: (email: string, password: string) => Promise<string | null>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const supabase = getSupabase();
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(supabase !== null);

  useEffect(() => {
    if (!supabase) return;
    void supabase.auth.getSession().then(({ data }) => {
      setSession(data.session);
      setLoading(false);
    });
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => data.subscription.unsubscribe();
  }, [supabase]);

  const value = useMemo<AuthValue>(
    () => ({
      status: !supabase ? "unconfigured" : loading ? "loading" : session ? "signedIn" : "signedOut",
      email: session?.user.email ?? null,
      // Returns an error message (or null on success). Messages come from Supabase and are shown as text.
      signIn: async (email, password) => (await supabase?.auth.signInWithPassword({ email, password }))?.error?.message ?? null,
      signUp: async (email, password) => (await supabase?.auth.signUp({ email, password }))?.error?.message ?? null,
      signOut: async () => void (await supabase?.auth.signOut()),
    }),
    [supabase, loading, session],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
