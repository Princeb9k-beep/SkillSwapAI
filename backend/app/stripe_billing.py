"""Stripe payments — Checkout sessions + webhook handling.

Active only when ``STRIPE_SECRET_KEY`` is set; otherwise the billing router keeps
its instant-upgrade stub so dev and free deployments work with no payment
provider (same graceful-degradation pattern as SMTP / Groq / Redis).

Prices are built inline from the app's own plan/pack catalog (``price_data``), so
there's nothing to pre-create in the Stripe dashboard beyond the API keys and a
webhook — the amounts always match ``plans.py``.
"""

from __future__ import annotations

import asyncio
import logging

import stripe
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .models import User
from .plans import PLANS, TOKEN_PACKS, add_purchased_tokens

logger = logging.getLogger("skillswap.billing")


def stripe_enabled() -> bool:
    return get_settings().stripe_configured


def _client() -> None:
    """Point the Stripe SDK at the configured key (idempotent)."""
    stripe.api_key = get_settings().stripe_secret_key


def _urls() -> tuple[str, str]:
    base = get_settings().frontend_url.rstrip("/")
    return f"{base}/plans?checkout=success", f"{base}/plans?checkout=cancel"


async def create_subscription_checkout(user: User, tier: str) -> str:
    """Create a recurring Checkout Session for a Pro/Elite subscription; return its URL."""
    plan = next((p for p in PLANS if p["tier"] == tier), None)
    if plan is None or plan["price_cents"] <= 0:
        raise ValueError("That plan can't be purchased.")
    _client()
    success_url, cancel_url = _urls()

    def _create():
        return stripe.checkout.Session.create(
            mode="subscription",
            success_url=success_url,
            cancel_url=cancel_url,
            client_reference_id=str(user.id),
            customer=user.stripe_customer_id or None,
            customer_email=None if user.stripe_customer_id else user.email,
            line_items=[
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": "usd",
                        "unit_amount": plan["price_cents"],
                        "recurring": {"interval": "month"},
                        "product_data": {"name": f"SkillSwap AI — {plan['name']}"},
                    },
                }
            ],
            metadata={"user_id": str(user.id), "kind": "subscription", "tier": tier},
            subscription_data={"metadata": {"user_id": str(user.id), "tier": tier}},
        )

    session = await asyncio.to_thread(_create)
    return session.url


async def create_pack_checkout(user: User, pack_id: str) -> str:
    """Create a one-time Checkout Session for an AI-token pack; return its URL."""
    pack = next((p for p in TOKEN_PACKS if p["id"] == pack_id), None)
    if pack is None:
        raise ValueError("Unknown token pack.")
    _client()
    success_url, cancel_url = _urls()

    def _create():
        return stripe.checkout.Session.create(
            mode="payment",
            success_url=success_url,
            cancel_url=cancel_url,
            client_reference_id=str(user.id),
            customer=user.stripe_customer_id or None,
            customer_email=None if user.stripe_customer_id else user.email,
            line_items=[
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": "usd",
                        "unit_amount": pack["price_cents"],
                        "product_data": {"name": f"{pack['tokens']:,} AI tokens — {pack['name']}"},
                    },
                }
            ],
            metadata={
                "user_id": str(user.id),
                "kind": "tokens",
                "pack": pack_id,
                "tokens": str(pack["tokens"]),
            },
        )

    session = await asyncio.to_thread(_create)
    return session.url


async def cancel_subscription(user: User) -> None:
    """Cancel the user's active Stripe subscription, if any (best-effort)."""
    if not user.stripe_subscription_id:
        return
    _client()
    sub_id = user.stripe_subscription_id
    try:
        await asyncio.to_thread(stripe.Subscription.delete, sub_id)
    except Exception:  # pragma: no cover - network/state; downgrade locally regardless
        logger.warning("Could not cancel Stripe subscription %s", sub_id)


# --- Stripe Connect (marketplace seller payouts) --------------------------
#
# Sellers onboard to a Stripe Express account; buyers pay through Checkout as a
# *destination charge*: the platform collects the payment, keeps its commission
# as the application fee, and Stripe transfers the rest to the seller's account
# automatically. Stripe handles seller identity checks, payouts and tax forms.

STRIPE_MIN_CHARGE_CENTS = 50  # Stripe's minimum card charge in USD


def account_ready(account: dict) -> bool:
    """True once a connected account can receive transfers and pay out."""
    return bool(account.get("details_submitted")) and bool(account.get("payouts_enabled"))


async def ensure_connect_account(user: User) -> str:
    """Return the user's Express account id, creating the account if needed."""
    if user.stripe_account_id:
        return user.stripe_account_id
    _client()

    def _create():
        return stripe.Account.create(
            type="express",
            email=user.email,
            capabilities={"transfers": {"requested": True}, "card_payments": {"requested": True}},
            business_profile={"product_description": "Tutoring, coaching and courses sold on SkillSwap AI"},
            metadata={"user_id": str(user.id)},
        )

    account = await asyncio.to_thread(_create)
    return account["id"]


async def create_onboarding_link(account_id: str) -> str:
    """A one-time Stripe-hosted onboarding URL for the seller."""
    _client()
    base = get_settings().frontend_url.rstrip("/")

    def _create():
        return stripe.AccountLink.create(
            account=account_id,
            refresh_url=f"{base}/market?payouts=refresh",
            return_url=f"{base}/market?payouts=return",
            type="account_onboarding",
        )

    link = await asyncio.to_thread(_create)
    return link["url"]


async def create_dashboard_link(account_id: str) -> str:
    """A login link to the seller's Express dashboard (balance, payouts)."""
    _client()
    link = await asyncio.to_thread(stripe.Account.create_login_link, account_id)
    return link["url"]


async def fetch_account(account_id: str) -> dict:
    _client()
    return await asyncio.to_thread(stripe.Account.retrieve, account_id)


async def create_marketplace_checkout(
    buyer: User, order, listing_title: str, currency: str, seller_account_id: str
) -> str:
    """Checkout for a marketplace booking as a destination charge; return its URL."""
    _client()
    base = get_settings().frontend_url.rstrip("/")

    def _create():
        return stripe.checkout.Session.create(
            mode="payment",
            success_url=f"{base}/market?checkout=success&order={order.id}",
            cancel_url=f"{base}/market?checkout=cancel&order={order.id}",
            client_reference_id=str(buyer.id),
            customer=buyer.stripe_customer_id or None,
            customer_email=None if buyer.stripe_customer_id else buyer.email,
            line_items=[
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": (currency or "usd").lower(),
                        "unit_amount": order.price_cents,
                        "product_data": {"name": listing_title[:250]},
                    },
                }
            ],
            payment_intent_data={
                "application_fee_amount": order.commission_cents,
                "transfer_data": {"destination": seller_account_id},
                "metadata": {"order_id": str(order.id)},
            },
            metadata={"user_id": str(buyer.id), "kind": "marketplace", "order_id": str(order.id)},
        )

    session = await asyncio.to_thread(_create)
    return session.url


async def refund_order(payment_intent_id: str) -> None:
    """Fully refund a marketplace charge, pulling back the seller's transfer and
    the platform fee so nobody keeps money for a cancelled booking. Raises on failure."""
    _client()

    def _refund():
        return stripe.Refund.create(
            payment_intent=payment_intent_id,
            reverse_transfer=True,
            refund_application_fee=True,
        )

    await asyncio.to_thread(_refund)


def construct_event(payload: bytes, sig_header: str) -> stripe.Event:
    """Verify a webhook payload and return the parsed event. Raises on bad signature.

    STRIPE_WEBHOOK_SECRET may hold several comma-separated secrets, because Stripe
    signs the platform endpoint and the connected-accounts (Connect) endpoint with
    different secrets even when both point at this same URL.
    """
    secrets = [s.strip() for s in get_settings().stripe_webhook_secret.split(",") if s.strip()]
    last_exc: Exception = ValueError("No Stripe webhook secret configured")
    for secret in secrets:
        try:
            return stripe.Webhook.construct_event(payload, sig_header, secret)
        except stripe.SignatureVerificationError as exc:
            last_exc = exc
    raise last_exc


async def _user_by_id(session: AsyncSession, user_id: str | None) -> User | None:
    if not user_id:
        return None
    try:
        return await session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


async def process_event(session: AsyncSession, event: dict) -> None:
    """Apply a verified Stripe event to the user's account (idempotent-ish)."""
    etype = event.get("type")
    obj = event.get("data", {}).get("object", {})

    if etype == "checkout.session.completed" and (obj.get("metadata") or {}).get("kind") == "marketplace":
        await _mark_order_paid(session, obj)
        return

    if etype == "account.updated":
        await _sync_account(session, obj)
        return

    if etype == "checkout.session.completed":
        meta = obj.get("metadata") or {}
        user = await _user_by_id(session, meta.get("user_id") or obj.get("client_reference_id"))
        if user is None:
            return
        if meta.get("kind") == "subscription":
            user.tier = meta.get("tier", user.tier)
            if obj.get("customer"):
                user.stripe_customer_id = obj["customer"]
            if obj.get("subscription"):
                user.stripe_subscription_id = obj["subscription"]
            await session.commit()
            logger.info("Activated %s subscription for user %s", user.tier, user.id)
        elif meta.get("kind") == "tokens":
            tokens = int(meta.get("tokens", "0") or 0)
            if obj.get("customer"):
                user.stripe_customer_id = obj["customer"]
            if tokens > 0:
                await add_purchased_tokens(session, user, tokens)
            await session.commit()
            logger.info("Credited %d tokens to user %s", tokens, user.id)

    elif etype in ("customer.subscription.deleted", "customer.subscription.canceled"):
        # A subscription ended (cancel / non-payment) -> back to Free.
        sub_id = obj.get("id")
        row = await session.execute(
            select(User).where(User.stripe_subscription_id == sub_id)
        )
        user = row.scalar_one_or_none()
        if user is not None:
            user.tier = "free"
            user.stripe_subscription_id = None
            await session.commit()
            logger.info("Subscription ended — user %s back on Free", user.id)


async def _mark_order_paid(session: AsyncSession, obj: dict) -> None:
    """A buyer finished paying for a marketplace booking."""
    from .models import MarketplaceOrder
    from .skills.notifications import create_notification

    if obj.get("payment_status") not in (None, "paid"):
        return  # async payment methods settle later; only card-paid sessions count
    meta = obj.get("metadata") or {}
    try:
        order = await session.get(MarketplaceOrder, int(meta.get("order_id", "")))
    except (TypeError, ValueError):
        return
    if order is None or order.paid or str(order.buyer_id) != str(meta.get("user_id")):
        return
    order.paid = True
    if obj.get("payment_intent"):
        order.stripe_payment_intent_id = obj["payment_intent"]
    create_notification(
        session,
        order.seller_id,
        type="system",
        title="New paid booking",
        body="A buyer paid for one of your listings — confirm it in the Marketplace.",
        link="/market",
    )
    await session.commit()
    logger.info("Marketplace order %s paid", order.id)


async def _sync_account(session: AsyncSession, account: dict) -> None:
    """Mirror a connected account's readiness onto the seller."""
    acct_id = account.get("id")
    if not acct_id:
        return
    row = await session.execute(select(User).where(User.stripe_account_id == acct_id))
    user = row.scalar_one_or_none()
    if user is None:
        return
    user.payouts_enabled = account_ready(account)
    await session.commit()

