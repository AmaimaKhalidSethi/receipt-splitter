import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Landing } from "../src/pages/Landing";
import { mockApi } from "./helpers";

describe("landing calculator", () => {
  it("calls the real calculator and shows the share and the Giveaway Box amount", async () => {
    const { calls } = mockApi([{ method: "POST", path: /splits\/calculate/, respond: () => ({ data: { currency: "PKR", total: "1004.00", participant_count: 3, base_share: "334.66", remainder: "0.02", shares: [], giveaway: "0.02", policy: "giveaway_box" } }) }]);
    render(<Landing />);
    expect(await screen.findByText("334.66")).toBeInTheDocument();
    expect(screen.getByText(/giveaway box:/i)).toHaveTextContent("0.02");
    expect(calls.at(-1)?.body).toEqual({ currency: "PKR", total: "1004", participants: 3, policy: "giveaway_box" });
  });

  it("does not call the server for invalid input", async () => {
    const { fn } = mockApi([]);
    const user = userEvent.setup();
    render(<Landing />);
    await user.clear(screen.getByLabelText(/people/i));
    await user.type(screen.getByLabelText(/people/i), "0");
    expect(await screen.findByText(/enter a total and a number of people/i)).toBeInTheDocument();
    expect(fn).not.toHaveBeenCalled();
  });

  it("shows a friendly error when the server rejects the request", async () => {
    mockApi([{ method: "POST", path: /splits\/calculate/, respond: () => ({ status: 429, error: { code: "rate_limited", message: "x" } }) }]);
    render(<Landing />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/going a little fast/i);
  });
});
