"""
Application configuration.

Loads settings from environment variables (and a local `.env` during development)
using pydantic-settings. Centralizing config here keeps the rest of the app free of
`os.getenv` calls and gives us one typed, validated source of truth.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- PostgreSQL -------------------------------------------------------
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "skillswapaidb"
    postgres_user: str = "postgres"
    postgres_password: str = ""
    # A full URL (e.g. Render's connection string) takes precedence when set.
    database_url: str = ""

    # --- Redis ------------------------------------------------------------
    redis_url: str = "redis://localhost:6379"
    redis_password: str = ""

    # --- Groq AI ----------------------------------------------------------
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    # --- App --------------------------------------------------------------
    app_env: str = "development"
    app_secret_key: str = "change-me"
    app_debug: bool = False
    cors_origins: str = "*"

    # Web Push (VAPID) — optional. When unset, push is disabled and the app
    # degrades to in-app notifications only.
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@skillswapai.app"

    # Comma-separated emails granted moderator/admin access (report triage).
    admin_emails: str = ""

    # --- Transactional email (SMTP) --------------------------------------
    # When smtp_host is set, verification / password-reset emails are actually
    # sent. Unset -> the app degrades to returning dev tokens (as before).
    # Works with any SMTP provider (SendGrid, Mailgun, Postmark, Gmail, ...).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True          # STARTTLS on 587 (set false for port 465 + smtp_ssl)
    smtp_ssl: bool = False              # implicit TLS (port 465)
    email_from: str = "SkillSwap AI <no-reply@skillswapai.app>"
    # Resend (resend.com) HTTP email API — preferred over SMTP when set, because
    # it sends over HTTPS (port 443), which hosts never block (unlike SMTP ports).
    resend_api_key: str = ""
    # Base URL of the frontend, used to build links in emails.
    frontend_url: str = "http://localhost:5173"

    # AI/cache tuning
    ai_cache_ttl_seconds: int = 60 * 60 * 24      # cache AI responses for a day
    lock_ttl_ms: int = 30_000                     # distributed lock lease

    # --- Observability ----------------------------------------------------
    # Emit logs as JSON (set true in production for log aggregators).
    log_json: bool = False
    # Sentry error monitoring — optional. When set, unhandled errors are reported.
    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = 0.0

    # AI token allowances — how many AI actions (1 token each) each tier gets per
    # month before it must buy a top-up. Elite is unlimited (see plans.py).
    free_ai_tokens: int = 100
    pro_ai_tokens: int = 2000

    # Referrals: bonus AI tokens granted to BOTH the inviter and the invitee when
    # a new user signs up with a referral code.
    referral_bonus_tokens: int = 200

    # Shared secret an external scheduler (e.g. Render Cron) sends as X-Cron-Secret
    # to trigger the daily-reminder job. Empty -> the endpoint is admin-only.
    cron_secret: str = ""

    # Held-back features to release (see app/features.py): comma-separated keys
    # such as "twin,academy", or "all". Empty -> launch lineup only.
    released_features: str = ""

    # --- OAuth sign-in (optional) ----------------------------------------
    # Set a provider's client id + secret to enable "Continue with …". Unset
    # providers simply don't appear. redirect_base defaults to frontend_url.
    google_client_id: str = ""
    google_client_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    discord_client_id: str = ""
    discord_client_secret: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    oauth_redirect_base: str = ""

    # --- Payments (Stripe, optional) -------------------------------------
    # Set stripe_secret_key to charge real money via Stripe Checkout; unset ->
    # the app keeps the instant-upgrade stub so dev/free deploys still work.
    # stripe_webhook_secret verifies incoming webhook events (required in prod).
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    @property
    def async_database_url(self) -> str:
        """Return a SQLAlchemy async URL, normalizing common Render formats."""
        if self.database_url:
            url = self.database_url
            # Render exposes `postgres://...`; SQLAlchemy needs the async driver.
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+asyncpg://", 1)
            elif url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            return url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def resend_configured(self) -> bool:
        """True when a Resend API key is set (HTTP email over HTTPS)."""
        return bool(self.resend_api_key.strip())

    @property
    def email_configured(self) -> bool:
        """True when the app can send email — via Resend (HTTP) or SMTP."""
        return self.resend_configured or bool(self.smtp_host.strip())

    @property
    def stripe_configured(self) -> bool:
        """True when a Stripe secret key is set, so real payments run."""
        return bool(self.stripe_secret_key.strip())


@lru_cache
def get_settings() -> Settings:
    """Cached accessor so settings are parsed only once per process."""
    return Settings()
