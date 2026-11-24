from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bluecoins_data_dir: Path = Field(default=Path("/data"))
    bluecoins_db_filename: str = Field(default="bluecoins.fydb")
    db_sync_check_interval_seconds: float = Field(default=5.0, ge=0.0)
    db_staging_dir: Path = Field(default=Path("/tmp/bluecoins-mcp"))

    sql_query_timeout_seconds: float = Field(default=5.0, gt=0.0, le=30.0)
    sql_max_rows_limit: int = Field(default=500, ge=1, le=5000)

    mcp_transport: Literal["http", "stdio"] = Field(default="http")
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = Field(default="INFO")

    auth_mode: Literal["bearer", "oauth", "none"] = Field(default="bearer")
    mcp_auth_tokens: str = Field(default="")
    allow_unauthenticated: bool = Field(default=False)

    oauth_provider: Literal["github", "google", "oidc"] | None = Field(default=None)
    oauth_client_id: str | None = Field(default=None)
    oauth_client_secret: str | None = Field(default=None)
    oauth_base_url: str | None = Field(default=None)
    oauth_allowed_identities: str = Field(default="")
    oauth_authorize_url: str | None = Field(default=None)
    oauth_token_url: str | None = Field(default=None)
    oauth_jwks_uri: str | None = Field(default=None)
    oauth_issuer: str | None = Field(default=None)

    @property
    def db_source_path(self) -> Path:
        return self.bluecoins_data_dir / self.bluecoins_db_filename

    @property
    def parsed_auth_tokens(self) -> list[str]:
        return [t.strip() for t in self.mcp_auth_tokens.split(",") if t.strip()]

    @property
    def parsed_oauth_allowed_identities(self) -> set[str]:
        return {
            ident.strip().lower()
            for ident in self.oauth_allowed_identities.split(",")
            if ident.strip()
        }
