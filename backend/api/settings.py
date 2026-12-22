"""Environment settings for the shared backend database."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[1]
LOCAL_SQLITE_PATH = BACKEND_ROOT / "simpletodo.sqlite3"
HOSTED_ENVIRONMENTS = {"staging", "production"}


class Settings(BaseSettings):
    """Runtime configuration shared by app, migrations and seed commands."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str | None = Field(default=None, alias="DATABASE_URL")
    app_environment: str | None = Field(default=None, alias="APP_ENV")
    preview_mode: bool = Field(default=False, alias="PREVIEW_MODE")
    seed_admin_email: str | None = Field(
        default=None,
        alias="SEED_ADMIN_EMAIL",
    )
    seed_admin_password: str | None = Field(
        default=None,
        alias="SEED_ADMIN_PASSWORD",
    )
    seed_admin_role: str | None = Field(
        default=None,
        alias="SEED_ADMIN_ROLE",
    )
    seed_initial_login: bool = Field(
        default=False,
        alias="SEED_INITIAL_LOGIN",
    )
    seed_admin_force_reset: bool = Field(
        default=False,
        alias="SEED_ADMIN_FORCE_RESET",
    )
    show_login_credentials: bool = Field(
        default=False,
        alias="SHOW_LOGIN_CREDENTIALS",
    )
    auth_provider_mode: str = Field(
        default="disabled",
        alias="AUTH_PROVIDER_MODE",
    )
    auth_provider_name: str = Field(
        default="work-directory",
        alias="AUTH_PROVIDER_NAME",
    )
    auth_provider_tenant: str | None = Field(
        default=None,
        alias="AUTH_PROVIDER_TENANT",
    )
    auth_client_id: str | None = Field(default=None, alias="AUTH_CLIENT_ID")
    auth_client_secret: str | None = Field(
        default=None,
        alias="AUTH_CLIENT_SECRET",
    )
    auth_authorize_url: str | None = Field(
        default=None,
        alias="AUTH_AUTHORIZE_URL",
    )
    auth_token_url: str | None = Field(default=None, alias="AUTH_TOKEN_URL")
    auth_userinfo_url: str | None = Field(
        default=None,
        alias="AUTH_USERINFO_URL",
    )
    auth_jwks_url: str | None = Field(default=None, alias="AUTH_JWKS_URL")
    auth_membership_url: str | None = Field(
        default=None,
        alias="AUTH_MEMBERSHIP_URL",
    )
    auth_issuer: str | None = Field(default=None, alias="AUTH_ISSUER")
    auth_audience: str | None = Field(default=None, alias="AUTH_AUDIENCE")
    auth_redirect_uri: str | None = Field(
        default=None,
        alias="AUTH_REDIRECT_URI",
    )
    auth_timeout_seconds: float = Field(
        default=5.0,
        alias="AUTH_TIMEOUT_SECONDS",
    )
    backup_health_status: str = Field(
        default="unknown",
        alias="BACKUP_HEALTH_STATUS",
    )
    simulated_provider_email: str = Field(
        default="owner@example.com",
        alias="SIMULATED_PROVIDER_EMAIL",
    )
    simulated_provider_subject: str = Field(
        default="local-owner",
        alias="SIMULATED_PROVIDER_SUBJECT",
    )
    simulated_provider_status: str = Field(
        default="active",
        alias="SIMULATED_PROVIDER_STATUS",
    )

    @field_validator("app_environment")
    @classmethod
    def normalize_environment(cls, value: str | None) -> str | None:
        """Normalize the environment label used by deployment checks."""
        if value is None:
            return None
        return value.strip().lower()

    @field_validator(
        "auth_provider_mode",
        "backup_health_status",
        "simulated_provider_status",
    )
    @classmethod
    def normalize_label(cls, value: str) -> str:
        """Normalize small enum-like settings from the environment."""
        return value.strip().lower()

    @computed_field
    @property
    def sqlite_fallback_path(self) -> Path:
        """Return the deterministic local fallback database path."""
        return LOCAL_SQLITE_PATH

    @computed_field
    @property
    def sqlalchemy_database_url(self) -> str:
        """Return the async SQLAlchemy URL after policy validation."""
        raw_url = self.database_url
        if not raw_url:
            self._ensure_fallback_allowed()
            return f"sqlite+aiosqlite:///{self.sqlite_fallback_path}"

        normalized_url = _normalize_database_url(raw_url)
        if self.app_environment is None:
            raise ValueError(
                "APP_ENV must be set when DATABASE_URL is configured."
            )
        if self.app_environment in HOSTED_ENVIRONMENTS:
            self._validate_hosted_url(normalized_url)
        return normalized_url

    @property
    def is_sqlite(self) -> bool:
        """Return whether the resolved database URL points at SQLite."""
        return self.sqlalchemy_database_url.startswith("sqlite")

    @property
    def is_hosted(self) -> bool:
        """Return whether the app is running in a hosted environment."""
        return self.app_environment in HOSTED_ENVIRONMENTS

    @property
    def simulated_provider_allowed(self) -> bool:
        """Return whether local automation may use simulated federation."""
        return not self.is_hosted

    @property
    def safe_auth_redirect_uri(self) -> str:
        """Return the fixed same-origin callback path or configured URL."""
        if self.auth_redirect_uri:
            return self.auth_redirect_uri
        return "/api/auth/callback"

    def _ensure_fallback_allowed(self) -> None:
        if self.app_environment in HOSTED_ENVIRONMENTS:
            raise ValueError(
                "DATABASE_URL is required for staging and production."
            )

    def _validate_hosted_url(self, database_url: str) -> None:
        if self.preview_mode:
            raise ValueError(
                "Preview mode is not allowed in hosted environments."
            )
        parsed = urlparse(database_url)
        if parsed.scheme.startswith("sqlite"):
            raise ValueError("SQLite is not allowed in hosted environments.")
        if not parsed.scheme.startswith("postgresql"):
            raise ValueError(
                "Hosted environments require managed PostgreSQL."
            )
        query = parse_qs(parsed.query)
        ssl_values = {
            item.lower()
            for values in query.values()
            for item in values
        }
        sslmode_values = {item.lower() for item in query.get("sslmode", [])}
        if "require" not in ssl_values and "require" not in sslmode_values:
            raise ValueError(
                "Hosted PostgreSQL DATABASE_URL must require TLS."
            )


def _normalize_database_url(database_url: str) -> str:
    """Normalize common database URLs to async SQLAlchemy drivers."""
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+asyncpg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace(
            "postgresql://",
            "postgresql+asyncpg://",
            1,
        )
    if database_url.startswith("sqlite:///"):
        return database_url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    return database_url


@lru_cache
def get_settings() -> Settings:
    """Return cached settings for the running process."""
    return Settings()
