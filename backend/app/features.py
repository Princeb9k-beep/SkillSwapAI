"""Feature release switches — features built but held back for later updates.

Every feature listed in ``HELD_BACK`` is fully built but hidden at launch: its
API answers 404 ``feature_unavailable``, the frontend drops it from navigation
and shows a "Coming soon" page on its route, and plan perks that depend on it
aren't advertised.

Ship an update by releasing features at deploy time, no code change needed:

    RELEASED_FEATURES=twin,academy     # release just these
    RELEASED_FEATURES=all              # release everything

Or remove an entry from ``HELD_BACK`` to make the release permanent.
"""

from __future__ import annotations

from fastapi import Depends

from .config import get_settings

# key -> user-facing name. Keys are shared with the frontend (GET /features).
HELD_BACK: dict[str, str] = {
    # Overlaps with a launch feature
    "partners": "Partners",
    "buddies": "Buddies",
    "translate": "Translate",
    "scanner": "Scanner",
    "academy": "Skill Academy",
    "stream": "Lesson stream",
    # Needs a critical mass of users
    "feed": "Activity feed",
    "community": "Community groups",
    "meetups": "Meetups",
    "rooms": "Live practice rooms",
    # Headline updates
    "twin": "AI Twin",
    "verify": "Skill verification",
    "flashcards": "Flashcards",
    "challenges": "Challenges",
    "discover": "Discover",
    # The Elite plan returns with the verification update
    "elite": "The Elite plan",
}


class FeatureUnavailable(Exception):
    """Raised when a held-back feature's API is called."""

    def __init__(self, key: str) -> None:
        self.key = key
        self.label = HELD_BACK.get(key, "This feature")
        super().__init__(f"Coming in a future update: {self.label}.")


def released() -> set[str]:
    raw = get_settings().released_features.strip().lower()
    if raw == "all":
        return set(HELD_BACK)
    return {k.strip() for k in raw.split(",") if k.strip()}


def is_enabled(key: str) -> bool:
    """True unless the feature is held back and not released."""
    return key not in HELD_BACK or key in released()


def disabled_features() -> list[str]:
    on = released()
    return sorted(k for k in HELD_BACK if k not in on)


def require_released(key: str):
    """Router/route dependency that refuses a held-back feature's endpoints."""

    async def dep() -> None:
        if not is_enabled(key):
            raise FeatureUnavailable(key)

    return Depends(dep)
