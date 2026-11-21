import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { WAKING_AFTER_MS } from "../src/hooks/useApiHealth";
import { authState, signIn } from "./authState";
import { mockApi } from "./helpers";

const healthy = { method: "GET", path: /\/health$/, respond: () => ({ data: undefined }) };
afterEach(() => vi.useRealTimers());

function serveHealth() {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok", version: "0.1.0" }), { status: 200 })));
}

describe("server status footer", () => {
  it("shows online once the health check succeeds", async () => {
    serveHealth();
    render(<App />);
    expect(await screen.findByText("Server online")).toBeInTheDocument();
  });
  it("shows unreachable when the request fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("down")));
    render(<App />);
    expect(await screen.findByText("Server unreachable")).toBeInTheDocument();
  });
  it("shows a waking state while the server is slow (cold start)", () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise(() => undefined)));
    render(<App />);
    act(() => void vi.advanceTimersByTime(WAKING_AFTER_MS));
    expect(screen.getByText(/waking the server/i)).toBeInTheDocument();
  });
});

describe("routing and auth gating", () => {
  it("renders the landing page with an accessible skip link and landmarks", () => {
    serveHealth();
    render(<App />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/split the bill/i);
    expect(screen.getByRole("link", { name: /skip to content/i })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toBeInTheDocument();
  });

  it.each(["#/new", "#/history", "#/giveaway"])("asks signed-out users to sign in on %s without calling the API", async (hash) => {
    const { fn } = mockApi([healthy]);
    window.location.hash = hash;
    render(<App />);
    expect(await screen.findByText(/to continue/i)).toBeInTheDocument();
    expect(fn.mock.calls.every(([u]) => String(u).endsWith("/health"))).toBe(true);
  });

  it("lets signed-in users reach the upload step", async () => {
    signIn();
    serveHealth();
    window.location.hash = "#/new";
    render(<App />);
    expect(await screen.findByRole("heading", { name: /upload a receipt/i })).toBeInTheDocument();
  });

  it("explains when accounts are not configured, but the calculator still works", async () => {
    authState.configured = false;
    serveHealth();
    window.location.hash = "#/new";
    render(<App />);
    expect(await screen.findByText(/accounts are not configured/i)).toBeInTheDocument();
  });

  it("falls back to the landing page for unknown hashes", () => {
    serveHealth();
    window.location.hash = "#/does-not-exist";
    render(<App />);
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
  });

  it("signs in through the form", async () => {
    serveHealth();
    window.location.hash = "#/signin";
    const user = userEvent.setup();
    render(<App />);
    await user.type(await screen.findByLabelText("Email"), "a@b.test");
    await user.type(screen.getByLabelText("Password"), "longenough1");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(window.location.hash).toBe("#/new");
  });
});
