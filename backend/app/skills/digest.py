"""Weekly digest email.

A once-a-week recap — streak, weekly XP, unread messages, top matches, and
marketplace orders waiting on the seller — meant to bring people back. Triggered
by an external scheduler hitting POST /digest/run (same cron-secret pattern as the
daily reminders). Idempotent: a user gets at most one digest per 6 days via
``last_digest_on``, so the scheduler can safely retry or run in batches.

Email-only by design: with no email provider configured the job is a no-op.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import create_scoped_token
from ..config import get_settings
from ..mailer import send_digest_email
from ..models import MarketplaceOrder, Message, User
from .gamification import week_key

logger = logging.getLogger("skillswap.digest")

UNSUBSCRIBE_PURPOSE = "digest_unsubscribe"
_UNSUBSCRIBE_TTL_MINUTES = 60 * 24 * 60  # links in old emails keep working ~2 months
_MIN_GAP = timedelta(days=6)


def unsubscribe_token(user_id: int) -> str:
    return create_scoped_token(user_id, UNSUBSCRIBE_PURPOSE, ttl_minutes=_UNSUBSCRIBE_TTL_MINUTES)


async def build_digest(session: AsyncSession, user: User, today: date | None = None) -> dict:
    """Collect the numbers and highlights for one user's digest."""
    today = today or date.today()
    this_week = week_key(today)
    last_week = week_key(today - timedelta(days=7))
    if user.week_key == this_week:
        week_label, week_xp = "XP this week", user.week_xp or 0
    elif user.week_key == last_week:
        week_label, week_xp = "XP last week", user.week_xp or 0
    else:
        week_label, week_xp = "XP last week", 0

    unread = (
        await session.execute(
            select(func.count())
            .select_from(Message)
            .where(Message.recipient_id == user.id, Message.read.is_(False))
        )
    ).scalar_one()

    pending_orders = (
        await session.execute(
            select(func.count())
            .select_from(MarketplaceOrder)
            .where(MarketplaceOrder.seller_id == user.id, MarketplaceOrder.status == "requested")
        )
    ).scalar_one()

    matches: list[dict] = []
    try:
        from .matching import find_matches  # local import: matching pulls in routers

        for m in (await find_matches(session, user, limit=3))[:3]:
            matches.append({"name": m.get("name") or "A learner", "compatibility": m.get("compatibility", 0)})
    except Exception:  # noqa: BLE001 — a digest without matches beats no digest
        logger.warning("Digest: couldn't load matches for user %s", user.id)

    return {
        "streak": user.streak or 0,
        "level": user.level or 1,
        "week_xp": int(week_xp),
        "week_label": week_label,
        "unread_messages": int(unread),
        "pending_orders": int(pending_orders),
        "matches": matches,
    }


async def send_digest(session: AsyncSession, user: User) -> str | None:
    """Build and send one user's digest. Returns None on success or an error string."""
    digest = await build_digest(session, user)
    return await send_digest_email(user, digest, unsubscribe_token(user.id))


async def run_weekly_digest(session: AsyncSession, limit: int = 500) -> int:
    """Send the digest to opted-in, verified users who haven't had one in 6 days.

    Processes at most ``limit`` users per call so a scheduler request can't run
    unbounded; anyone skipped is picked up by the next call. Returns how many
    digests were sent.
    """
    if not get_settings().email_configured:
        logger.info("Weekly digest skipped — no email provider configured")
        return 0
    today = date.today()
    cutoff = today - _MIN_GAP
    users = (
        await session.execute(
            select(User)
            .where(
                User.weekly_digest.is_(True),
                User.email_verified.is_(True),
                (User.last_digest_on.is_(None)) | (User.last_digest_on <= cutoff),
            )
            .order_by(User.id)
            .limit(limit)
        )
    ).scalars().all()

    sent = 0
    for user in users:
        try:
            err = await send_digest(session, user)
        except Exception:  # noqa: BLE001 — one bad user mustn't stop the batch
            logger.exception("Digest failed for user %s", user.id)
            continue
        if err is None:
            user.last_digest_on = today
            sent += 1
            await session.commit()
        else:
            logger.warning("Digest not sent to user %s: %s", user.id, err)

    logger.info("Weekly digest sent to %d user(s)", sent)
    return sent
