import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../src/hooks/useAuth";
import { Giveaway } from "../src/pages/Giveaway";
import { History } from "../src/pages/History";
import { signIn } from "./authState";
import { mockApi } from "./helpers";

const tx = (id: string, amount: string, after: string) => ({ id, split_id: "s", kind: "deposit", amount, balance_after: after, created_at: "2026-11-14T10:00:00Z" });
const authed = signIn; // AuthProvider installs the token provider from the (mocked) session
const r = (id: string, merchant: string) => ({ id, merchant, receipt_date: "2026-11-14", currency: "PKR", total: "100.00", has_split: true, created_at: "2026-11-14T10:00:00Z" });

describe("Giveaway Box dashboard", () => {
  it("shows empty states", async () => {
    authed();
    mockApi([
      { method: "GET", path: /giveaway-box$/, respond: () => ({ data: [] }) },
      { method: "GET", path: /transactions/, respond: () => ({ data: { items: [], next_cursor: null } }) },
    ]);
    render(<AuthProvider><Giveaway /></AuthProvider>);
    expect(await screen.findByText("The box is empty")).toBeInTheDocument();
    expect(await screen.findByText("No transactions yet")).toBeInTheDocument();
  });

  it("shows balances, history and loads more pages", async () => {
    authed();
    mockApi([
      { method: "GET", path: /giveaway-box$/, respond: () => ({ data: [{ currency: "PKR", balance: "0.04", updated_at: "2026-11-14T10:00:00Z" }] }) },
      { method: "GET", path: /transactions\?limit=20$/, respond: () => ({ data: { items: [tx("t2", "0.02", "0.04")], next_cursor: "CUR" } }) },
      { method: "GET", path: /transactions\?limit=20&cursor=CUR/, respond: () => ({ data: { items: [tx("t1", "0.02", "0.02")], next_cursor: null } }) },
    ]);
    const user = userEvent.setup();
    render(<AuthProvider><Giveaway /></AuthProvider>);
    expect(await screen.findByText("PKR balance")).toBeInTheDocument();
    expect(screen.getAllByText("0.04").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("table", { name: /deposits into the giveaway box/i })).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: /load more/i }));
    expect(await screen.findAllByRole("row")).toHaveLength(3); // header + 2 deposits
    expect(screen.queryByRole("button", { name: /load more/i })).not.toBeInTheDocument();
  });

  it("shows an error with a retry that recovers", async () => {
    authed();
    let fail = true;
    mockApi([
      { method: "GET", path: /giveaway-box$/, respond: () => ({ data: [] }) },
      { method: "GET", path: /transactions/, respond: () => (fail ? { status: 503, error: { code: "db_unavailable", message: "x" } } : { data: { items: [tx("t1", "0.02", "0.02")], next_cursor: null } }) },
    ]);
    const user = userEvent.setup();
    render(<AuthProvider><Giveaway /></AuthProvider>);
    expect(await screen.findByRole("alert")).toHaveTextContent(/database is waking up/i);
    fail = false;
    await user.click(screen.getByRole("button", { name: /try again/i }));
    expect(await screen.findByRole("table")).toBeInTheDocument();
  });
});

describe("History", () => {
  it("shows the empty state", async () => {
    authed();
    mockApi([{ method: "GET", path: /receipts\?limit/, respond: () => ({ data: { items: [], next_cursor: null } }) }]);
    render(<AuthProvider><History /></AuthProvider>);
    expect(await screen.findByText("No receipts yet")).toBeInTheDocument();
  });

  it("requires a second click to delete, then removes the receipt", async () => {
    authed();
    const { calls } = mockApi([
      { method: "GET", path: /receipts\?limit/, respond: () => ({ data: { items: [r("a", "Cafe A"), r("b", "Cafe B")], next_cursor: null } }) },
      { method: "DELETE", path: /receipts\/a$/, respond: () => ({ status: 204 }) },
    ]);
    const user = userEvent.setup();
    render(<AuthProvider><History /></AuthProvider>);
    await user.click(await screen.findByRole("button", { name: "Delete Cafe A" }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false); // first click only asks
    await user.click(screen.getByRole("button", { name: /confirm delete/i }));
    await vi_waitGone("Cafe A");
    expect(screen.getByText("Cafe B")).toBeInTheDocument();
  });
});

async function vi_waitGone(text: string) {
  const { waitFor } = await import("@testing-library/react");
  await waitFor(() => expect(screen.queryByText(text)).not.toBeInTheDocument());
}
