"""
SkillSwap AI — FastAPI application entry point.

Run locally:
    uvicorn main:app --reload
Run on Render:
    uvicorn main:app --host 0.0.0.0 --port $PORT

This module wires everything together:
  * lifespan startup/shutdown initializes the async DB engine, Redis pool, and Groq
    client, and closes them cleanly (system-design-primer: manage resources explicitly).
  * a global exception handler returns the standard UX/UI Pro Max response envelope so
    the frontend renders errors consistently.
  * a lightweight rate limiter protects the AI endpoints and the upstream Groq quota.
  * all feature routers (roadmap, projects, resume, interview, lessons) are mounted.
"""

from __future__ import annotations

import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status

# Serve the PWA manifest with the correct content type.
mimetypes.add_type("application/manifest+json", ".webmanifest")
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.database import dispose_engine, get_engine, get_sessionmaker
from app.features import FeatureUnavailable, disabled_features, require_released
from app.groq_client import init_groq
from app.observability import configure_logging, init_sentry
from app.redis_client import close_redis, init_redis
from app.resilience import TokenBucketRateLimiter
from app.responses import error, ok
from app.seed import seed_starter_content
from app.routers import (
    academy,
    auth,
    billing,
    buddies,
    certificates,
    challenges,
    coach,
    digest,
    communities,
    feed,
    flashcards,
    health,
    interview,
    lessons,
    marketplace,
    matches,
    meetups,
    messages,
    moderation,
    notifications,
    oauth,
    partnerships,
    payouts,
    push,
    portfolio,
    progress,
    realtime,
    referrals,
    reminders,
    projects,
    reputation,
    resume,
    roadmap,
    rooms,
    scanner,
    search,
    sessions,
    translate,
    twin,
    skills,
    users,
    verification,
)

configure_logging()
init_sentry()
logger = logging.getLogger("skillswap")
access_logger = logging.getLogger("skillswap.access")

# Protect AI-heavy endpoints: 30 requests/minute per user (fails open if Redis down).
# Match the exact API paths (not prefixes) so SPA page routes that share a name —
# /interview, /resume, /lessons — are never rate-limited on navigation.
ai_rate_limiter = TokenBucketRateLimiter(limit=30, window_seconds=60)
_AI_PATHS = frozenset({
    "/roadmap",
    "/projects/suggest",
    "/resume/build",
    "/interview/start",
    "/interview/answer",
    "/lessons/daily",
    "/coach/chat",
    "/scanner/analyze",
    "/challenges/today",
    "/translate",
})


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and tear down backing services around the app's lifetime."""
    settings = get_settings()
    logger.info("Starting SkillSwap AI (env=%s)", settings.app_env)
    get_engine()            # create the async DB engine
    await init_redis()      # connect Redis (degrades gracefully if unavailable)
    init_groq()             # create Groq client if a key is configured
    # Seed platform-owned starter content (official communities) so the app has
    # something real to show on day one. Idempotent; never blocks startup.
    try:
        async with get_sessionmaker()() as session:
            await seed_starter_content(session)
    except Exception:
        logger.exception("Skipping starter-content seed")
    try:
        yield
    finally:
        await close_redis()
        await dispose_engine()
        logger.info("SkillSwap AI shut down cleanly")


app = FastAPI(
    title="SkillSwap AI",
    version="1.0.0",
    description=(
        "Duolingo-style gamified learning + ChatGPT-style guidance + LinkedIn "
        "Learning-style career progression, powered by Groq."
    ),
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    """Structured per-request access log (method, path, status, duration)."""
    import time as _time

    start = _time.perf_counter()
    response = await call_next(request)
    duration_ms = round((_time.perf_counter() - start) * 1000, 1)
    access_logger.info(
        "%s %s -> %s (%sms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    return response


@app.middleware("http")
async def rate_limit_ai(request: Request, call_next):
    """Apply the AI rate limiter to expensive endpoints, keyed by X-User-Id/IP."""
    if request.url.path in _AI_PATHS:
        who = request.headers.get("X-User-Id") or (request.client.host if request.client else "anon")
        if not await ai_rate_limiter.allow(f"ai:{who}"):
            return error(
                "You're going a bit fast — please wait a moment and try again.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="rate_limited",
            )
    return await call_next(request)


# --- Uniform error envelope (UX/UI Pro Max consistency) -------------------
@app.exception_handler(FeatureUnavailable)
async def feature_unavailable_handler(request: Request, exc: FeatureUnavailable):
    return error(str(exc), status_code=status.HTTP_404_NOT_FOUND, code="feature_unavailable")


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return error(str(exc.detail), status_code=exc.status_code, code="http_error")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return error(
        "Some fields were invalid. Please check your input.",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        code="validation_error",
        details=exc.errors(),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s", request.url.path)
    return error(
        "Something went wrong on our end. Please try again.",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="internal_error",
    )


# --- API routes -----------------------------------------------------------
# Registered BEFORE the SPA catch-all below so they always take precedence.
app.include_router(health.router)


@app.get("/features", tags=["health"])
async def features() -> object:
    """Which built features are held back for a later update (public)."""
    return ok(data={"disabled": disabled_features()})


app.include_router(academy.router, dependencies=[require_released("academy")])
app.include_router(auth.router)
app.include_router(oauth.router)
app.include_router(billing.router)
app.include_router(payouts.router)
app.include_router(realtime.router)
app.include_router(referrals.router)
app.include_router(reminders.router)
app.include_router(digest.router)
app.include_router(users.router)
app.include_router(skills.router)
app.include_router(matches.router)
app.include_router(search.router)
app.include_router(sessions.router)
app.include_router(meetups.router, dependencies=[require_released("meetups")])
app.include_router(messages.router)
app.include_router(moderation.router)
app.include_router(notifications.router)
app.include_router(partnerships.router, dependencies=[require_released("partners")])
app.include_router(push.router)
app.include_router(progress.router)
app.include_router(communities.router, dependencies=[require_released("community")])
app.include_router(verification.router, dependencies=[require_released("verify")])
app.include_router(portfolio.router)
app.include_router(reputation.router)
app.include_router(marketplace.router)
app.include_router(coach.router)
app.include_router(scanner.router, dependencies=[require_released("scanner")])
app.include_router(challenges.router, dependencies=[require_released("challenges")])
app.include_router(buddies.router, dependencies=[require_released("buddies")])
app.include_router(certificates.router, dependencies=[require_released("verify")])
app.include_router(feed.router, dependencies=[require_released("feed")])
app.include_router(flashcards.router, dependencies=[require_released("flashcards")])
app.include_router(twin.router, dependencies=[require_released("twin")])
app.include_router(translate.router, dependencies=[require_released("translate")])
app.include_router(rooms.router, dependencies=[require_released("rooms")])
app.include_router(roadmap.router)
app.include_router(projects.router)
app.include_router(resume.router)
app.include_router(interview.router)
app.include_router(lessons.router)


# --- Serve the built React frontend (single-app deployment) ---------------
# One process serves both the API (above) and the SPA. When frontend/dist
# exists (produced by `npm run build`), its assets are mounted and every
# non-API path returns index.html so React Router can handle client-side
# routes (deep links like /dashboard). If dist is absent (API-only dev),
# we fall back to a small JSON welcome at /.
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

# Doc/JSON endpoints that must keep serving their own HTML/JSON, not the SPA.
_SPA_EXCLUDE_EXACT = frozenset({"/docs", "/redoc", "/openapi.json"})

# index.html and the service worker must never be cached long: they reference
# hash-named asset chunks, so a stale copy points at chunks that 404 after a
# deploy (which manifests as a blank/black screen when a lazy route loads).
_NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}


def _index_response() -> FileResponse:
    return FileResponse(FRONTEND_DIST / "index.html", headers=_NO_CACHE)


@app.middleware("http")
async def spa_navigation_fallback(request: Request, call_next):
    """Serve the SPA shell for browser navigations (Accept: text/html) so
    client-side routes like /matches, /rooms, /progress survive a reload or
    bookmark instead of hitting the same-named API endpoint. The SPA's own
    fetch/XHR calls send Accept: */*, so they still reach the API untouched."""
    if (
        FRONTEND_DIST.is_dir()
        and request.method == "GET"
        and "text/html" in request.headers.get("accept", "")
        and request.url.path not in _SPA_EXCLUDE_EXACT
        and not request.url.path.startswith("/assets/")
        # Skip real files (they have an extension: .js, .png, .webmanifest…).
        and "." not in request.url.path.rsplit("/", 1)[-1]
    ):
        return _index_response()
    return await call_next(request)


if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str) -> FileResponse:
        # Serve real files that exist (serviceWorker.js, icons, etc.);
        # otherwise return index.html for the SPA to route.
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            # The service worker must revalidate so SW updates roll out promptly.
            if full_path.endswith("serviceWorker.js") or full_path == "index.html":
                return FileResponse(candidate, headers=_NO_CACHE)
            return FileResponse(candidate)
        return _index_response()

else:

    @app.get("/")
    async def root() -> object:
        return ok(
            data={"name": "SkillSwap AI", "docs": "/docs", "health": "/health"},
            message="Welcome to SkillSwap AI (frontend not built)",
        )
