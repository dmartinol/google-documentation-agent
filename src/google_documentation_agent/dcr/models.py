"""Models for Google Marketplace Dynamic Client Registration."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DCRErrorCode(StrEnum):
    """RFC 7591 error codes used by the handler."""

    INVALID_REQUEST = "invalid_request"
    INVALID_SOFTWARE_STATEMENT = "invalid_software_statement"
    UNAPPROVED_SOFTWARE_STATEMENT = "unapproved_software_statement"
    INVALID_REDIRECT_URI = "invalid_redirect_uri"
    INVALID_CLIENT_METADATA = "invalid_client_metadata"
    SERVER_ERROR = "server_error"


class GoogleClaims(BaseModel):
    """Google-specific software_statement claims."""

    order: str = Field(min_length=1)


class GoogleJWTClaims(BaseModel):
    """Validated Google software_statement claims."""

    model_config = ConfigDict(extra="allow")

    iss: str
    sub: str = Field(min_length=1)
    aud: str
    iat: int
    exp: int
    auth_app_redirect_uris: list[str] = Field(default_factory=list)
    google: GoogleClaims

    @property
    def order_id(self) -> str:
        """Return the Marketplace order ID."""
        return self.google.order

    @property
    def account_id(self) -> str:
        """Return the procurement account ID."""
        return self.sub


class DCRRequest(BaseModel):
    """RFC 7591 registration request."""

    software_statement: str = Field(min_length=1)


class DCRResponse(BaseModel):
    """RFC 7591 registration response."""

    client_id: str
    client_secret: str
    client_secret_expires_at: int = 0
    client_id_issued_at: int = Field(
        default_factory=lambda: int(datetime.now(UTC).timestamp())
    )
    redirect_uris: list[str]
    grant_types: list[str]
    token_endpoint_auth_method: str = "client_secret_basic"


class RegisteredClient(BaseModel):
    """Persisted registration information; the secret remains encrypted."""

    client_id: str
    client_secret_encrypted: str
    order_id: str
    account_id: str
    redirect_uris: list[str] = Field(default_factory=list)
    grant_types: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)
