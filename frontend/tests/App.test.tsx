import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { WAKING_AFTER_MS } from "../src/hooks/useApiHealth";

beforeEach(() => {
  vi.stubEnv("VITE_API_BASE_URL", "https://api.example.com");
});

afterEach(() => {
  vi.useRealTimers();
});

describe("App server status", () => {
  it("shows online once the health check succeeds", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: "ok", version: "0.1.0" }),
      }),
    );
    render(<App />);
    expect(await screen.findByRole("status")).toHaveTextContent("Server online");
  });

  it("shows unreachable when the request fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network down")));
    render(<App />);
    expect(await screen.findByText("Server unreachable")).toBeInTheDocument();
  });

  it("shows a waking state while the server is slow (Render cold start)", () => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise(() => {})));
    render(<App />);
    expect(screen.getByRole("status")).toHaveTextContent("Contacting server");
    act(() => {
      vi.advanceTimersByTime(WAKING_AFTER_MS);
    });
    expect(screen.getByRole("status")).toHaveTextContent(/waking the server/i);
  });
});
