/**
 * Build-time configuration. Lazy functions (not constants) so a missing production value fails
 * loudly where it is used. Every VITE_* value is bundled into public JavaScript: anon/publishable
 * keys only, never service-role keys.
 */
export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "");
  if (!raw) {
    throw new Error("VITE_API_BASE_URL is not set");
  }
  return raw.replace(/\/+$/, "");
}

export function getSupabaseConfig(): { url: string; anonKey: string } | null {
  const url = import.meta.env.VITE_SUPABASE_URL;
  const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;
  return url && anonKey ? { url, anonKey } : null;
}
