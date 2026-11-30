"""Seller payouts via Stripe Connect (Express).

- GET  /payouts/status     — is the seller set up to get paid? (refreshes from Stripe)
- POST /payouts/onboard    — create the Express account if needed; return an onboarding URL
- POST /payouts/dashboard  — return a login link to the seller's Stripe Express dashboard

Without STRIPE_SECRET_KEY these report that payments are off, and the
marketplace keeps its request-only booking flow.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from .. import stripe_billing
from ..database import get_session
from ..deps import get_current_user
from ..models import User
from ..responses import error, ok

router = APIRouter(prefix="/payouts", tags=["payouts"])
logger = logging.getLogger("skillswap.payouts")


def _status(user: User) -> dict:
    return {
        "payments_enabled": stripe_billing.stripe_enabled(),
        "connected": bool(user.stripe_account_id),
        "payouts_enabled": bool(user.payouts_enabled),
    }


@router.get("/status")
async def status(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> object:
    """Current payout readiness. Re-checks Stripe when onboarding is unfinished,
    so returning from onboarding updates immediately even before the webhook."""
    if stripe_billing.stripe_enabled() and user.stripe_account_id and not user.payouts_enabled:
        try:
            account = await stripe_billing.fetch_account(user.stripe_account_id)
            db_user = await session.get(User, user.id)
            db_user.payouts_enabled = stripe_billing.account_ready(account)
            await session.commit()
            user = db_user
        except Exception:  # noqa: BLE001 — report the last known state
            logger.warning("Couldn't refresh Stripe account for user %s", user.id)
    return ok(data=_status(user))


@router.post("/onboard")
async def onboard(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> object:
    """Start (or resume) Stripe onboarding and return the hosted onboarding URL."""
    if not stripe_billing.stripe_enabled():
        return error("Payments aren't enabled on this server yet.", status_code=409, code="payments_disabled")
    db_user = await session.get(User, user.id)
    try:
        account_id = await stripe_billing.ensure_connect_account(db_user)
        if db_user.stripe_account_id != account_id:
            db_user.stripe_account_id = account_id
            await session.commit()
        url = await stripe_billing.create_onboarding_link(account_id)
    except Exception:
        logger.exception("Stripe Connect onboarding failed")
        return error("We couldn't start payout setup. Please try again.", status_code=502, code="onboarding_failed")
    return ok(data={"url": url}, message="Redirecting to Stripe to set up payouts…")


@router.post("/dashboard")
async def dashboard(user: User = Depends(get_current_user)) -> object:
    """Link to the seller's Stripe Express dashboard (earnings, payouts, bank)."""
    if not stripe_billing.stripe_enabled():
        return error("Payments aren't enabled on this server yet.", status_code=409, code="payments_disabled")
    if not user.stripe_account_id or not user.payouts_enabled:
        return error("Finish payout setup first.", status_code=409, code="payouts_required")
    try:
        url = await stripe_billing.create_dashboard_link(user.stripe_account_id)
    except Exception:
        logger.exception("Stripe dashboard link failed")
        return error("We couldn't open your payout dashboard. Please try again.", status_code=502, code="dashboard_failed")
    return ok(data={"url": url})
