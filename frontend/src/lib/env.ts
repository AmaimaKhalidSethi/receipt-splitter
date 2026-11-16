/**
 * Resolve the backend base URL from the build-time env.
 * Lazy (a function, not a constant) so a missing production value fails loudly where it is
 * used instead of silently pointing at localhost or the wrong origin.
 */
export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "");
  if (!raw) {
    throw new Error("VITE_API_BASE_URL is not set");
  }
  return raw.replace(/\/+$/, "");
}
