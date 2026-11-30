import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import Marketplace from "./Marketplace.jsx";

const api = {
  getListings: vi.fn(),
  getOrders: vi.fn(),
  payoutsStatus: vi.fn(),
  payoutsOnboard: vi.fn(),
  bookListing: vi.fn(),
  updateOrder: vi.fn(),
};
const notify = vi.fn();

vi.mock("../api/client.js", () => ({
  api: new Proxy({}, { get: (_t, k) => (...args) => api[k](...args) }),
}));
vi.mock("../context/AppContext.jsx", () => ({ useApp: () => ({ notify }) }));

const LISTING = {
  id: 7, seller_id: 2, seller_name: "Sal", title: "Python tutoring", kind: "tutoring",
  description: null, price_cents: 5000, currency: "USD", bookable: true,
};

beforeEach(() => {
  Object.values(api).forEach((f) => f.mockReset());
  notify.mockReset();
  api.getOrders.mockResolvedValue({ as_buyer: [], as_seller: [] });
  Object.defineProperty(window, "location", {
    configurable: true,
    value: { ...window.location, assign: vi.fn(), search: "", pathname: "/market" },
  });
});

const wrap = () => render(<MemoryRouter><Marketplace /></MemoryRouter>);

describe("Marketplace payments", () => {
  it("prompts sellers to set up payouts when payments are on", async () => {
    api.getListings.mockResolvedValue([]);
    api.payoutsStatus.mockResolvedValue({ payments_enabled: true, connected: false, payouts_enabled: false });
    api.payoutsOnboard.mockResolvedValue({ url: "https://connect.stripe.test/x" });
    wrap();
    fireEvent.click(await screen.findByRole("button", { name: "Set up payouts" }));
    await waitFor(() => expect(window.location.assign).toHaveBeenCalledWith("https://connect.stripe.test/x"));
  });

  it("redirects to Stripe Checkout when booking a paid listing", async () => {
    api.getListings.mockResolvedValue([LISTING]);
    api.payoutsStatus.mockResolvedValue({ payments_enabled: true, connected: false, payouts_enabled: false });
    api.bookListing.mockResolvedValue({ id: 1, checkout_url: "https://checkout.stripe.test/s" });
    wrap();
    fireEvent.click(await screen.findByRole("button", { name: "Book" }));
    await waitFor(() => expect(window.location.assign).toHaveBeenCalledWith("https://checkout.stripe.test/s"));
  });

  it("disables booking when the seller can't take payments", async () => {
    api.getListings.mockResolvedValue([{ ...LISTING, bookable: false }]);
    api.payoutsStatus.mockResolvedValue({ payments_enabled: true, connected: true, payouts_enabled: true });
    wrap();
    expect(await screen.findByRole("button", { name: "Unavailable" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Earnings & payouts" })).toBeInTheDocument();
  });

  it("keeps the request-only notice when payments are off", async () => {
    api.getListings.mockResolvedValue([]);
    api.payoutsStatus.mockResolvedValue({ payments_enabled: false });
    wrap();
    expect(await screen.findByText(/Payments aren't enabled on this server yet/)).toBeInTheDocument();
  });
});
