import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { NewReceipt } from "../src/pages/NewReceipt";
import { AuthProvider } from "../src/hooks/useAuth";
import { signIn } from "./authState";
import { draft, mockApi } from "./helpers";

const receipt = { id: "r1", merchant: "Al-Barkat", currency: "PKR", total: "1004.00", receipt_date: null, subtotal: "1004.00", tax: "0.00", discount: "0.00", tip: "0.00", items: [], split: null, created_at: "2026-11-14T10:00:00Z" };
const split = { id: "abcdef12-0000", receipt_id: "r1", currency: "PKR", total: "1004.00", participant_count: 3, base_share: "334.66", remainder: "0.02", giveaway: "0.02", policy: "giveaway_box", created_at: "2026-11-14T10:00:00Z",
  participants: [1, 2, 3].map((p) => ({ position: p, name: ["Ayesha", "Bilal", "=Chand"][p - 1], amount: "334.66" })) };
const calc = { currency: "PKR", total: "1004.00", participant_count: 3, base_share: "334.66", remainder: "0.02", shares: [], giveaway: "0.02", policy: "giveaway_box" };

function setup(extra: Parameters<typeof mockApi>[0] = []) {
  signIn();
  return mockApi([
    { method: "POST", path: /receipts\/upload/, respond: () => ({ status: 202, data: { job_id: "j1" } }) },
    { method: "GET", path: /receipts\/jobs\/j1/, respond: () => ({ data: { job_id: "j1", status: "done", draft, ocr_confidence: 91, rotation_degrees: 0, engine: "tesseract", error_code: null } }) },
    { method: "POST", path: /receipts\/confirm/, respond: () => ({ status: 201, data: receipt }) },
    { method: "POST", path: /splits\/calculate/, respond: () => ({ data: calc }) },
    { method: "POST", path: /splits\/save/, respond: () => ({ status: 201, data: { split, giveaway_balance: "0.02", replayed: false } }) },
    ...extra,
  ]);
}
const renderWizard = () => render(<AuthProvider><NewReceipt /></AuthProvider>);

describe("receipt wizard", () => {
  it("walks the whole journey: upload, review, participants, result", async () => {
    const { calls } = setup();
    const user = userEvent.setup();
    renderWizard();

    await user.upload(document.querySelector("input[type=file]") as HTMLInputElement, new File([new Uint8Array([1, 2, 3])], "r.png", { type: "image/png" }));
    await user.click(await screen.findByRole("button", { name: /review the details/i }, { timeout: 4000 }));
    await user.click(await screen.findByRole("button", { name: /confirm receipt/i }));

    // participants: bump to 3, name them, preview comes from the REAL endpoint
    await screen.findByRole("heading", { name: /who is splitting/i });
    await user.click(screen.getByRole("button", { name: "More participants" }));
    expect(await screen.findByText(/334\.66/)).toBeInTheDocument();
    expect(screen.getByText(/goes to the giveaway box/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /save this split/i }));

    expect(await screen.findByRole("heading", { name: /split saved/i })).toBeInTheDocument();
    const table = screen.getByRole("table", { name: /amount owed/i });
    expect(table).toHaveTextContent("Ayesha");
    expect(table).toHaveTextContent("=Chand"); // shown as inert text, never interpreted
    expect(screen.getByText(/box balance/i)).toHaveTextContent("0.02");
    const save = calls.find((c) => c.path.includes("splits/save"));
    expect(save?.body).toEqual({ receipt_id: "r1", participant_names: ["Person 1", "Person 2", "Person 3"], policy: "giveaway_box" }); // no amounts are ever sent
    expect(save?.headers.get("Idempotency-Key")).toBeTruthy();
  });

  it("rejects an oversized or wrong-type file before any request is made", async () => {
    const { fn } = setup();
    const user = userEvent.setup({ applyAccept: false });
    renderWizard();
    const input = document.querySelector("input[type=file]") as HTMLInputElement;
    await user.upload(input, new File(["x"], "notes.txt", { type: "text/plain" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/jpeg, png or webp/i);
    await user.upload(input, new File([new Uint8Array(5 * 1024 * 1024 + 1)], "big.png", { type: "image/png" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/larger than 5 mb/i);
    expect(fn).not.toHaveBeenCalled();
  });

  it("shows the server's message when upload is rejected, and allows manual entry", async () => {
    setup([{ method: "POST", path: /receipts\/upload/, respond: () => ({ status: 415, error: { code: "type_mismatch", message: "x" } }) }]);
    // later routes win only if matched first, so put the override first
    mockApi([
      { method: "POST", path: /receipts\/upload/, respond: () => ({ status: 415, error: { code: "type_mismatch", message: "x" } }) },
    ]);
    const user = userEvent.setup();
    renderWizard();
    await user.upload(document.querySelector("input[type=file]") as HTMLInputElement, new File([new Uint8Array([1])], "r.png", { type: "image/png" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/does not match its content/i);
    await user.click(screen.getByRole("button", { name: /enter the receipt by hand/i }));
    expect(await screen.findByRole("heading", { name: /check the details/i })).toBeInTheDocument();
  });

  it("handles a failed OCR job gracefully with retry and manual options", async () => {
    signIn();
    mockApi([
      { method: "POST", path: /receipts\/upload/, respond: () => ({ status: 202, data: { job_id: "j2" } }) },
      { method: "GET", path: /receipts\/jobs\/j2/, respond: () => ({ data: { job_id: "j2", status: "failed", draft: null, error_code: "ocr_timeout" } }) },
    ]);
    const user = userEvent.setup();
    renderWizard();
    await user.upload(document.querySelector("input[type=file]") as HTMLInputElement, new File([new Uint8Array([1])], "r.png", { type: "image/png" }));
    expect(await screen.findByRole("alert", {}, { timeout: 4000 })).toHaveTextContent(/took too long/i);
    expect(screen.getByRole("button", { name: /try another photo/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /enter it by hand/i }));
    expect(await screen.findByRole("heading", { name: /check the details/i })).toBeInTheDocument();
  });

  it("surfaces 'already split' and keeps the user on the participants step", async () => {
    setup();
    mockApi([
      { method: "POST", path: /receipts\/confirm/, respond: () => ({ status: 201, data: receipt }) },
      { method: "POST", path: /splits\/calculate/, respond: () => ({ data: calc }) },
      { method: "POST", path: /splits\/save/, respond: () => ({ status: 409, error: { code: "already_split", message: "x" } }) },
    ]);
    const user = userEvent.setup();
    renderWizard();
    await user.click(screen.getByRole("button", { name: /enter the receipt by hand/i }));
    await user.selectOptions(screen.getByLabelText("Currency"), "PKR");
    await user.click(screen.getByRole("button", { name: /add an item/i }));
    await user.type(screen.getByLabelText("Item 1 name"), "Dinner");
    await user.type(screen.getByLabelText("Line total"), "1004.00");
    await user.click(screen.getByRole("button", { name: /confirm receipt/i }));
    await user.click(await screen.findByRole("button", { name: /save this split/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/already been split/i);
    expect(screen.getByRole("heading", { name: /who is splitting/i })).toBeInTheDocument();
  });

  it("blocks saving while a participant name is blank", async () => {
    setup();
    const user = userEvent.setup();
    vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
    renderWizard();
    await user.click(screen.getByRole("button", { name: /enter the receipt by hand/i }));
    await user.selectOptions(screen.getByLabelText("Currency"), "PKR");
    await user.click(screen.getByRole("button", { name: /add an item/i }));
    await user.type(screen.getByLabelText("Item 1 name"), "Dinner");
    await user.type(screen.getByLabelText("Line total"), "1004.00");
    await user.click(screen.getByRole("button", { name: /confirm receipt/i }));
    await user.clear(await screen.findByLabelText("Name 1"));
    expect(screen.getByRole("button", { name: /save this split/i })).toBeDisabled();
    expect(screen.getByText("Name is required.")).toBeInTheDocument();
  });
});
