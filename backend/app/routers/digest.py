"""Weekly digest endpoints.

- POST /digest/run          — scheduler trigger (X-Cron-Secret) or admin.
- GET  /digest/preview      — the current user's digest rendered as HTML.
- POST /digest/me           — email the current user their digest now.
- POST /digest/unsubscribe  — public one-click opt-out via the emailed token.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import decode_scoped_token
from ..config import get_settings
from ..database import get_session
from ..deps import get_current_user, get_optional_user, user_is_admin
from ..mailer import digest_unsubscribe_url, render_digest
from ..models import User
from ..responses import error, ok
from ..skills.digest import (
    UNSUBSCRIBE_PURPOSE,
    build_digest,
    run_weekly_digest,
    send_digest,
    unsubscribe_token,
)

router = APIRouter(prefix="/digest", tags=["digest"])


class UnsubscribeRequest(BaseModel):
    token: str = Field(min_length=10, max_length=2000)


@router.post("/run")
async def run(
    x_cron_secret: str | None = Header(default=None),
    user: User | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_session),
) -> object:
    """Send this week's digests. Authorized by the cron secret or an admin."""
    secret = get_settings().cron_secret
    authorized = (secret and x_cron_secret == secret) or (user and user_is_admin(user))
    if not authorized:
        return error("Not authorized to run the digest.", status_code=403, code="forbidden")
    if not get_settings().email_configured:
        return ok(data={"sent": 0}, message="Email isn't configured, so no digests were sent.")
    sent = await run_weekly_digest(session)
    return ok(data={"sent": sent}, message=f"Weekly digest sent to {sent} user(s).")


@router.get("/preview")
async def preview(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> object:
    """Render the current user's digest so they can see it without email."""
    digest = await build_digest(session, user)
    subject, _text, html = render_digest(
        user, digest, digest_unsubscribe_url(unsubscribe_token(user.id))
    )
    return ok(data={"subject": subject, "html": html, "digest": digest})


@router.post("/me")
async def send_to_me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> object:
    """Email the current user their digest right now (doesn't affect the schedule)."""
    if not get_settings().email_configured:
        return error(
            "This server isn't set up to send email yet — use Preview to see your digest.",
            status_code=409,
            code="email_not_configured",
        )
    err = await send_digest(session, user)
    if err is not None:
        return error(f"We couldn't send your digest — {err}.", status_code=502, code="email_send_failed")
    return ok(message=f"Digest sent to {user.email}.")


@router.post("/unsubscribe")
async def unsubscribe(
    payload: UnsubscribeRequest,
    session: AsyncSession = Depends(get_session),
) -> object:
    """Turn off the weekly digest from the link in the email — no sign-in needed."""
    user_id = decode_scoped_token(payload.token, UNSUBSCRIBE_PURPOSE)
    if user_id is None:
        return error("This unsubscribe link is invalid or has expired.", status_code=400, code="bad_token")
    user = await session.get(User, user_id)
    if user is None:
        return error("Account not found.", status_code=404, code="not_found")
    user.weekly_digest = False
    await session.commit()
    return ok(data={"weekly_digest": False}, message="You're unsubscribed from the weekly digest.")
