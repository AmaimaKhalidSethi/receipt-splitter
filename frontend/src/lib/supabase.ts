import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { getSupabaseConfig } from "./env";

let client: SupabaseClient | null | undefined;

/** The browser client uses ONLY the public anon key; row-level security protects the data. */
export function getSupabase(): SupabaseClient | null {
  if (client === undefined) {
    const config = getSupabaseConfig();
    client = config ? createClient(config.url, config.anonKey) : null;
  }
  return client;
}
