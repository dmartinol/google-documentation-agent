"""Configuration for the Google Marketplace Handler."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed settings for the Marketplace Handler."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    environment: Literal["local", "staging", "production"] = Field(default="local")
    debug: bool = Field(default=False)
    handler_host: str = Field(default="0.0.0.0")
    handler_port: int = Field(default=8081, ge=1, le=65535)

    database_url: str = Field(
        default="sqlite+aiosqlite:///:memory:",
        description=(
            "SQLAlchemy async database URL; managed environments require Cloud SQL PostgreSQL."
        ),
    )
    database_require_ssl: bool = Field(default=False)
    database_pool_size: int = Field(default=5, ge=1)
    database_max_overflow: int = Field(default=10, ge=0)
    database_connect_timeout: float = Field(default=10, gt=0)

    google_cloud_project: str = Field(default="")
    marketplace_product: str = Field(default="")
    pubsub_audience: str = Field(
        default="",
        description="Expected audience for Google Pub/Sub push OIDC tokens.",
    )

    dcr_expected_audience: str = Field(
        default="",
        description="Expected audience in Google software_statement JWTs.",
    )
    dcr_encryption_key: str = Field(
        default="",
        description="Fernet key used to encrypt DCR client secrets.",
    )
    dcr_client_name_prefix: str = Field(default="google-documentation-agent-")

    gma_api_base_url: str = Field(
        default="https://sso.stage.redhat.com/auth/realms/redhat-external/apis/beta/acs/v1/"
    )
    gma_client_id: str = Field(default="")
    gma_client_secret: str = Field(default="")
    gma_token_endpoint: str = Field(
        default=(
            "https://sso.stage.redhat.com/auth/realms/redhat-external/"
            "protocol/openid-connect/token"
        )
    )
    gma_timeout: float = Field(default=30, gt=0)

    @model_validator(mode="after")
    def validate_deployment_settings(self) -> "Settings":
        """Fail fast on unsafe or incomplete managed-environment settings."""
        if self.environment == "local":
            return self

        if not self.database_url.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use postgresql+asyncpg:// in managed environments")
        if not self.dcr_encryption_key:
            raise ValueError("DCR_ENCRYPTION_KEY is required in managed environments")
        if not self.pubsub_audience:
            raise ValueError("PUBSUB_AUDIENCE is required in managed environments")
        if not self.dcr_expected_audience:
            raise ValueError("DCR_EXPECTED_AUDIENCE is required in managed environments")
        if not self.gma_client_id or not self.gma_client_secret:
            raise ValueError(
                "GMA_CLIENT_ID and GMA_CLIENT_SECRET are required in managed environments"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
