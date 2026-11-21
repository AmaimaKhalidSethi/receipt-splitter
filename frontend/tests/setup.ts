import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import { authState } from "./authState";

// The Supabase client is replaced everywhere: tests never touch the network or real auth.
vi.mock("../src/lib/supabase", async () => {
  const { authState: state } = await import("./authState");
  const client = {
    auth: {
      getSession: () => Promise.resolve({ data: { session: state.session } }),
      onAuthStateChange: () => ({ data: { subscription: { unsubscribe: () => undefined } } }),
      signInWithPassword: vi.fn(() => Promise.resolve({ error: null })),
      signUp: vi.fn(() => Promise.resolve({ error: null })),
      signOut: vi.fn(() => Promise.resolve({ error: null })),
    },
  };
  return { getSupabase: () => (state.configured ? client : null) };
});

beforeEach(() => {
  authState.configured = true;
  authState.session = null;
  window.location.hash = "";
  vi.stubEnv("VITE_API_BASE_URL", "https://api.example.com");
});

// Vitest runs with globals disabled, so Testing Library's automatic cleanup is not registered.
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
