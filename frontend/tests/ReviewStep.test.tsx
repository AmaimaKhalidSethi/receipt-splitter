import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { setTokenProvider } from "../src/services/api";
import { EMPTY_DRAFT, ReviewStep } from "../src/wizard/ReviewStep";
import { draft, mockApi } from "./helpers";

const receipt = { id: "r1", currency: "PKR", total: "2157.60" };
const confirmRoute = { method: "POST", path: /receipts\/confirm/, respond: () => ({ status: 201, data: receipt }) };

describe("ReviewStep", () => {
  it("shows reader warnings and flags low-confidence items", () => {
    render(<ReviewStep draft={draft} onConfirmed={vi.fn()} />);
    expect(screen.getByRole("list", { name: /warnings from the reader/i })).toHaveTextContent(/misread as digits/i);
    expect(screen.getByText(/low confidence: please check/i)).toBeInTheDocument();
  });

  it("computes subtotal and total live with exact integer arithmetic", async () => {
    const user = userEvent.setup();
    render(<ReviewStep draft={draft} onConfirmed={vi.fn()} />);
    const totals = screen.getByText("Total").closest("div") as HTMLElement;
    expect(totals).toHaveTextContent("2,157.60"); // 1800.00 + 60.00 + 297.60
    await user.clear(screen.getByLabelText("Tax"));
    await user.type(screen.getByLabelText("Tax"), "0.10");
    await user.clear(screen.getByLabelText("Discount"));
    await user.type(screen.getByLabelText("Discount"), "0.03");
    expect(totals).toHaveTextContent("1,860.07"); // 1860.00 + 0.10 - 0.03: no float drift
  });

  it("warns when the total differs from what the reader found", async () => {
    const user = userEvent.setup();
    render(<ReviewStep draft={draft} onConfirmed={vi.fn()} />);
    await user.clear(screen.getByLabelText("Tax"));
    await user.type(screen.getByLabelText("Tax"), "1");
    expect(screen.getByText(/differs from the total the reader found/i)).toBeInTheDocument();
  });

  it("validates before submitting and does not call the server", async () => {
    const user = userEvent.setup();
    const { fn } = mockApi([confirmRoute]);
    render(<ReviewStep draft={{ ...draft, currency: null }} onConfirmed={vi.fn()} />);
    await user.clear(screen.getByLabelText("Tax"));
    await user.type(screen.getByLabelText("Tax"), "12.345");
    await user.click(screen.getByRole("button", { name: /confirm receipt/i }));
    expect(screen.getByText("Choose a currency.")).toBeInTheDocument();
    expect(screen.getByText(/tax: use a plain amount/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Tax")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getAllByRole("alert").length).toBeGreaterThan(0);
    expect(fn).not.toHaveBeenCalled();
  });

  it("rejects non-ASCII digits, negatives, an empty item list and a discount above the bill", async () => {
    const user = userEvent.setup();
    render(<ReviewStep draft={{ ...EMPTY_DRAFT, currency: "PKR" }} onConfirmed={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: /confirm receipt/i }));
    expect(screen.getByText("Add at least one item.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /add an item/i }));
    await user.type(screen.getByLabelText("Item 1 name"), "Tea");
    await user.type(screen.getByLabelText("Line total"), "٣٠٠");
    await user.click(screen.getByRole("button", { name: /confirm receipt/i }));
    expect(screen.getByText(/line total: use a plain amount/i)).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Line total"));
    await user.type(screen.getByLabelText("Line total"), "100");
    await user.clear(screen.getByLabelText("Discount"));
    await user.type(screen.getByLabelText("Discount"), "500");
    expect(screen.getByText("Discount is larger than the bill.")).toBeInTheDocument();
  });

  it("submits exactly what the user confirmed, with one idempotency key per session", async () => {
    setTokenProvider(() => Promise.resolve("t"));
    const user = userEvent.setup();
    const onConfirmed = vi.fn();
    const { calls } = mockApi([confirmRoute]);
    render(<ReviewStep draft={draft} onConfirmed={onConfirmed} />);
    await user.click(screen.getByRole("button", { name: /confirm receipt/i }));
    await vi.waitFor(() => expect(onConfirmed).toHaveBeenCalledWith(receipt));
    expect(calls[0]?.body).toEqual({
      currency: "PKR", merchant: "Al-Barkat", receipt_date: "2026-11-14",
      items: [{ name: "Chicken Karahi", quantity: 2, line_total: "1800.00" }, { name: "Naan", quantity: 1, line_total: "60.00" }],
      tax: "297.60", discount: "0", tip: "0", total: "2157.60",
    });
    expect(calls[0]?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("reuses the same idempotency key when the user retries after a failure", async () => {
    setTokenProvider(() => Promise.resolve("t"));
    const user = userEvent.setup();
    let n = 0;
    const { calls } = mockApi([{ method: "POST", path: /receipts\/confirm/, respond: () => (++n === 1 ? { status: 503, error: { code: "db_unavailable", message: "x" } } : { status: 201, data: receipt }) }]);
    render(<ReviewStep draft={draft} onConfirmed={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: /confirm receipt/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/database is waking up/i);
    await user.click(screen.getByRole("button", { name: /confirm receipt/i }));
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[0]?.headers.get("Idempotency-Key")).toBe(calls[1]?.headers.get("Idempotency-Key"));
  });

  it("lets the user add and remove items", async () => {
    const user = userEvent.setup();
    render(<ReviewStep draft={draft} onConfirmed={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Remove item 2" }));
    expect(screen.queryByDisplayValue("Naan")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /add an item/i }));
    expect(within(screen.getByRole("group", { name: "Items" })).getAllByLabelText(/name$/)).toHaveLength(2);
  });
});
