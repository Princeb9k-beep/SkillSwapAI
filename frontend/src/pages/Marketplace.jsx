// Marketplace (spec §3.7): list paid tutoring/courses/templates, book them, and
// track orders. With Stripe on, sellers set up payouts (Stripe Connect) and
// buyers pay at Checkout; without it, bookings are recorded as requests.

import { useEffect, useRef, useState } from "react";
import { api } from "../api/client.js";
import { useApp } from "../context/AppContext.jsx";
import { ErrorBanner, EmptyState } from "../components/States.jsx";
import { SkeletonPage } from "../components/Skeleton.jsx";

const money = (cents) => `$${(cents / 100).toFixed(2)}`;
const KINDS = ["tutoring", "coaching", "course", "template"];

function CreateListing({ onCreated }) {
  const { notify } = useApp();
  const [form, setForm] = useState({ title: "", kind: "tutoring", description: "", price: "" });
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.createListing({
        title: form.title,
        kind: form.kind,
        description: form.description || null,
        price_cents: Math.round(parseFloat(form.price || "0") * 100),
      });
      setForm({ title: "", kind: "tutoring", description: "", price: "" });
      notify("Listing published", "success");
      onCreated();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card form" onSubmit={submit}>
      <h3>Offer a service</h3>
      <label>
        Title
        <input
          required
          value={form.title}
          placeholder="1-on-1 Python tutoring"
          onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
        />
      </label>
      <label>
        Type
        <select
          value={form.kind}
          onChange={(e) => setForm((f) => ({ ...f, kind: e.target.value }))}
        >
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {k[0].toUpperCase() + k.slice(1)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Price (USD)
        <input
          required
          type="number"
          min="0"
          step="0.01"
          inputMode="decimal"
          value={form.price}
          placeholder="50.00"
          onChange={(e) => setForm((f) => ({ ...f, price: e.target.value }))}
        />
      </label>
      <label>
        Description
        <textarea
          rows={2}
          value={form.description}
          onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
        />
      </label>
      <button className="btn btn-primary" disabled={busy} aria-busy={busy}>
        {busy ? "Publishing…" : "Publish listing"}
      </button>
    </form>
  );
}

// Seller payout setup (Stripe Connect Express). Only shown when payments are on.
function PayoutsCard({ payouts }) {
  const { notify } = useApp();
  const [busy, setBusy] = useState(false);

  async function go(fn) {
    setBusy(true);
    try {
      const res = await fn();
      window.location.assign(res.url);
    } catch (err) {
      notify(err.message, "error");
      setBusy(false);
    }
  }

  if (payouts.payouts_enabled) {
    return (
      <div className="card payouts-card">
        <div>
          <h3>Payouts active</h3>
          <p className="muted">
            Buyers pay at checkout and your share lands in your bank automatically.
          </p>
        </div>
        <button className="btn" disabled={busy} onClick={() => go(api.payoutsDashboard)}>
          {busy ? "Opening…" : "Earnings & payouts"}
        </button>
      </div>
    );
  }
  return (
    <div className="card payouts-card">
      <div>
        <h3>{payouts.connected ? "Finish setting up payouts" : "Get paid for what you teach"}</h3>
        <p className="muted">
          Connect a bank account through Stripe to sell paid sessions and courses. You
          keep 85% of every sale.
        </p>
      </div>
      <button className="btn btn-primary" disabled={busy} onClick={() => go(api.payoutsOnboard)}>
        {busy ? "Redirecting…" : payouts.connected ? "Continue setup" : "Set up payouts"}
      </button>
    </div>
  );
}

function OrderRow({ o, role, onUpdate }) {
  return (
    <div className="card order-row">
      <div className="row-between">
        <strong>{o.listing_title}</strong>
        <span className="order-badges">
          {o.paid && <span className="badge status-paid">paid</span>}
          <span className={`badge status-${o.awaiting_payment ? "awaiting" : o.status}`}>
            {o.awaiting_payment ? "awaiting payment" : o.status}
          </span>
        </span>
      </div>
      <p className="muted">
        {money(o.price_cents)}
        {role === "seller" && ` · you net ${money(o.seller_net_cents)} (fee ${money(o.commission_cents)})`}
      </p>
      <div className="community-actions">
        {role === "seller" && o.status === "requested" && !o.awaiting_payment && (
          <button className="btn btn-primary" onClick={() => onUpdate(o.id, "confirmed")}>
            Confirm
          </button>
        )}
        {role === "seller" && o.status === "requested" && !o.awaiting_payment && (
          <button className="btn btn-ghost" onClick={() => onUpdate(o.id, "cancelled")}>
            {o.paid ? "Decline & refund" : "Decline"}
          </button>
        )}
        {role === "seller" && o.status === "confirmed" && (
          <button className="btn btn-primary" onClick={() => onUpdate(o.id, "completed")}>
            Mark completed
          </button>
        )}
        {role === "buyer" && o.status === "requested" && (
          <button className="btn btn-danger" onClick={() => onUpdate(o.id, "cancelled")}>
            {o.paid ? "Cancel & refund" : "Cancel"}
          </button>
        )}
      </div>
    </div>
  );
}

export default function Marketplace() {
  const { notify } = useApp();
  const [listings, setListings] = useState([]);
  const [orders, setOrders] = useState({ as_buyer: [], as_seller: [] });
  const [payouts, setPayouts] = useState({ payments_enabled: false });
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const handledReturn = useRef(false);

  async function load() {
    setStatus("loading");
    setError(null);
    try {
      const [l, o, p] = await Promise.all([
        api.getListings(),
        api.getOrders(),
        api.payoutsStatus().catch(() => ({ payments_enabled: false })),
      ]);
      setListings(l);
      setOrders(o);
      setPayouts(p);
      setStatus("ready");
    } catch (err) {
      setError(err.message);
      setStatus("error");
    }
  }

  // Returning from Stripe Checkout or payout onboarding.
  useEffect(() => {
    if (handledReturn.current) return;
    handledReturn.current = true;
    const params = new URLSearchParams(window.location.search);
    const checkout = params.get("checkout");
    const order = params.get("order");
    const payoutsReturn = params.get("payouts");
    if (!checkout && !payoutsReturn) {
      load();
      return;
    }
    window.history.replaceState(null, "", window.location.pathname);
    (async () => {
      if (checkout === "success") {
        notify("Payment received — the seller will confirm your booking.", "success");
      } else if (checkout === "cancel") {
        // Drop the unpaid order so it doesn't linger as "awaiting payment".
        if (order) await api.updateOrder(order, "cancelled").catch(() => {});
        notify("Checkout cancelled — you weren't charged.", "info");
      } else if (payoutsReturn === "refresh") {
        notify("That setup link expired — tap Continue setup to pick up where you left off.", "info");
      }
      await load();
    })();
  }, []);

  async function book(id) {
    try {
      const res = await api.bookListing(id);
      if (res?.checkout_url) {
        window.location.assign(res.checkout_url);
        return;
      }
      notify("Booked — the seller will confirm.", "success");
      load();
    } catch (err) {
      notify(err.message, "error");
    }
  }

  async function updateOrder(id, s) {
    try {
      await api.updateOrder(id, s);
      load();
    } catch (err) {
      notify(err.message, "error");
    }
  }

  if (status === "loading") return <SkeletonPage cards={3} label="Loading marketplace…" />;
  if (status === "error") return <ErrorBanner message={error} onRetry={load} />;

  return (
    <section>
      <h1>Marketplace</h1>
      {payouts.payments_enabled ? (
        <>
          <p className="muted">
            Payments are processed securely by Stripe. Sellers keep 85% of each sale;
            a 15% platform fee applies.
          </p>
          <PayoutsCard payouts={payouts} />
        </>
      ) : (
        <div className="card notice">
          Payments aren't enabled on this server yet — bookings are recorded as
          requests and the seller confirms. A 15% platform fee applies.
        </div>
      )}

      <CreateListing onCreated={load} />

      <h2>Browse</h2>
      {listings.length === 0 ? (
        <EmptyState icon="tag" title="No listings yet" hint="Be the first to offer a service above — a tutoring session, a code review, a design critique. It shows up here for everyone to book." />
      ) : (
        <div className="grid">
          {listings.map((l) => (
            <article className="card listing-card" key={l.id}>
              <span className="badge">{l.kind}</span>
              <h3>{l.title}</h3>
              {l.description && <p className="muted">{l.description}</p>}
              <p className="listing-price">{money(l.price_cents)}</p>
              <p className="muted">by {l.seller_name}</p>
              <button
                className="btn btn-primary"
                onClick={() => book(l.id)}
                disabled={l.bookable === false}
                title={l.bookable === false ? "This seller isn't taking payments right now" : undefined}
              >
                {l.bookable === false ? "Unavailable" : "Book"}
              </button>
            </article>
          ))}
        </div>
      )}

      {(orders.as_buyer.length > 0 || orders.as_seller.length > 0) && (
        <>
          <h2>Your orders</h2>
          {orders.as_seller.length > 0 && (
            <>
              <h3>Selling</h3>
              {orders.as_seller.map((o) => (
                <OrderRow key={`s${o.id}`} o={o} role="seller" onUpdate={updateOrder} />
              ))}
            </>
          )}
          {orders.as_buyer.length > 0 && (
            <>
              <h3>Buying</h3>
              {orders.as_buyer.map((o) => (
                <OrderRow key={`b${o.id}`} o={o} role="buyer" onUpdate={updateOrder} />
              ))}
            </>
          )}
        </>
      )}
    </section>
  );
}
