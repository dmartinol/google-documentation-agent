"""Dynamic Client Registration service."""

import logging
from collections.abc import Callable
from typing import Protocol

from cryptography.fernet import Fernet, InvalidToken

from google_documentation_agent.config import get_settings
from google_documentation_agent.dcr.gma_client import GMAClientError, GMAClientResponse
from google_documentation_agent.dcr.google_jwt import GoogleJWTValidator
from google_documentation_agent.dcr.models import DCRResponse, GoogleJWTClaims
from google_documentation_agent.dcr.repository import DCRClientRepository
from google_documentation_agent.marketplace.service import (
    ProcurementService,
    ProcurementValidationError,
)

logger = logging.getLogger(__name__)


class DCRError(RuntimeError):
    """Base DCR failure."""


class InvalidSoftwareStatementError(DCRError):
    """Raised for invalid Google software_statement JWTs."""


class UnapprovedSoftwareStatementError(DCRError):
    """Raised when procurement validation rejects an order."""


class JWTValidatorProtocol(Protocol):
    async def validate(self, software_statement: str) -> GoogleJWTClaims: ...


class ProcurementValidatorProtocol(Protocol):
    async def validate_registration(self, account_id: str, order_id: str) -> None: ...


class GMAClientProtocol(Protocol):
    async def create_tenant(
        self,
        order_id: str,
        redirect_uris: list[str] | None = None,
    ) -> GMAClientResponse: ...

    async def delete_tenant(self, client_id: str) -> None: ...


class DCRService:
    """Register OAuth clients idempotently for Google Marketplace orders."""

    def __init__(
        self,
        validator: JWTValidatorProtocol | None = None,
        repository: DCRClientRepository | None = None,
        procurement_service: ProcurementValidatorProtocol | None = None,
        gma_client_factory: Callable[[], GMAClientProtocol] | None = None,
        encryption_key: str | None = None,
    ) -> None:
        settings = get_settings()
        self._validator = validator or GoogleJWTValidator()
        self._repository = repository or DCRClientRepository()
        self._procurement_service = procurement_service or ProcurementService()
        self._gma_client_factory = gma_client_factory
        self._fernet = Fernet(encryption_key or settings.dcr_encryption_key.encode())

    async def register(self, software_statement: str) -> DCRResponse:
        """Validate and register a DCR request, returning stable credentials."""
        claims = await self._validate_statement(software_statement)
        await self._validate_procurement(claims)

        existing = await self._repository.get_by_order_id(claims.order_id)
        if existing is not None:
            logger.info("Returning existing DCR client for order %s", claims.order_id)
            return self._response_from_stored(
                existing.client_id,
                existing.client_secret_encrypted,
                claims,
            )

        gma_client = self._get_gma_client()
        gma_response = await gma_client.create_tenant(
            claims.order_id,
            claims.auth_app_redirect_uris,
        )
        encrypted_secret = self.encrypt_secret(gma_response.client_secret)

        stored = await self._repository.create(
            client_id=gma_response.client_id,
            client_secret_encrypted=encrypted_secret,
            order_id=claims.order_id,
            account_id=claims.account_id,
            redirect_uris=claims.auth_app_redirect_uris,
            grant_types=["authorization_code", "refresh_token", "client_credentials"],
            metadata={"client_name": gma_response.name, "jwt_issuer": claims.iss},
        )

        if stored.client_id != gma_response.client_id:
            logger.warning("Resolving concurrent DCR registration for order %s", claims.order_id)
            try:
                await gma_client.delete_tenant(gma_response.client_id)
            except GMAClientError:
                logger.exception("Failed to clean up an orphaned GMA client")
            return self._response_from_stored(
                stored.client_id,
                stored.client_secret_encrypted,
                claims,
            )

        return DCRResponse(
            client_id=gma_response.client_id,
            client_secret=gma_response.client_secret,
            redirect_uris=claims.auth_app_redirect_uris,
            grant_types=["authorization_code", "refresh_token", "client_credentials"],
        )

    async def delete_client(self, order_id: str) -> None:
        """Delete the GMA tenant and local registration for an order."""
        stored = await self._repository.get_by_order_id(order_id)
        if stored is None:
            return
        await self._get_gma_client().delete_tenant(stored.client_id)
        await self._repository.delete_by_order_id(order_id)

    def encrypt_secret(self, client_secret: str) -> str:
        """Encrypt a client secret for storage."""
        return self._fernet.encrypt(client_secret.encode()).decode()

    def decrypt_secret(self, encrypted_secret: str) -> str:
        """Decrypt a stored client secret without logging it."""
        try:
            return self._fernet.decrypt(encrypted_secret.encode()).decode()
        except InvalidToken as error:
            raise DCRError("Stored client secret cannot be decrypted") from error

    async def _validate_statement(self, software_statement: str) -> GoogleJWTClaims:
        try:
            return await self._validator.validate(software_statement)
        except ValueError as error:
            raise InvalidSoftwareStatementError(str(error)) from error

    async def _validate_procurement(self, claims: GoogleJWTClaims) -> None:
        try:
            await self._procurement_service.validate_registration(
                claims.account_id,
                claims.order_id,
            )
        except ProcurementValidationError as error:
            raise UnapprovedSoftwareStatementError(str(error)) from error

    def _get_gma_client(self) -> GMAClientProtocol:
        if self._gma_client_factory is not None:
            return self._gma_client_factory()
        from google_documentation_agent.dcr.gma_client import get_gma_client

        return get_gma_client()

    def _response_from_stored(
        self,
        client_id: str,
        encrypted_secret: str,
        claims: GoogleJWTClaims,
    ) -> DCRResponse:
        return DCRResponse(
            client_id=client_id,
            client_secret=self.decrypt_secret(encrypted_secret),
            redirect_uris=claims.auth_app_redirect_uris,
            grant_types=["authorization_code", "refresh_token", "client_credentials"],
        )


_dcr_service: DCRService | None = None


def get_dcr_service() -> DCRService:
    """Return the process-wide DCR service."""
    global _dcr_service
    if _dcr_service is None:
        _dcr_service = DCRService()
    return _dcr_service
