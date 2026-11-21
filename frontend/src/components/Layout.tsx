import type { ReactNode } from "react";
import { useApiHealth } from "../hooks/useApiHealth";
import { useAuth } from "../hooks/useAuth";
import { navigate, type Route } from "../lib/router";
import { ApiStatus } from "./ApiStatus";
import { Button } from "./ui";

const NAV: [Route, string][] = [["/new", "New split"], ["/history", "History"], ["/giveaway", "Giveaway Box"]];

export function Layout({ route, children }: { route: Route; children: ReactNode }) {
  const auth = useAuth();
  const health = useApiHealth();
  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only">Skip to content</a>
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-3 px-6 py-4">
          <a href="#/" className="font-display text-lg">Receipt Splitter <span className="text-brass">&amp; Giveaway Box</span></a>
          <nav aria-label="Main" className="flex flex-wrap items-center gap-4 text-sm">
            {NAV.map(([to, label]) => (
              <a key={to} href={`#${to}`} aria-current={route === to ? "page" : undefined} className={route === to ? "text-fg underline underline-offset-8" : "text-muted hover:text-fg"}>{label}</a>
            ))}
            {auth.status === "signedIn" ? (
              <Button variant="ghost" onClick={() => void auth.signOut().then(() => navigate("/"))}>Sign out</Button>
            ) : (
              auth.status !== "unconfigured" && <a href="#/signin" className="text-muted hover:text-fg">Sign in</a>
            )}
          </nav>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-4xl px-6 py-8">{children}</main>
      <footer className="mx-auto flex max-w-4xl items-center justify-between px-6 py-6 text-xs text-muted">
        <span>Receipts are read in memory and never stored.</span>
        <ApiStatus status={health} />
      </footer>
    </div>
  );
}
