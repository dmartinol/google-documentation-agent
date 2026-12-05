"""Procurement validation and entitlement state transitions."""

import logging
from datetime import datetime
from typing import Any, Protocol

import google.auth
import google.auth.transport.requests
import httpx

from google_documentation_agent.config import get_settings
from google_documentation_agent.marketplace.models import (
    Entitlement,
    EntitlementState,
    ProcurementEvent,
    ProcurementEventType,
)
from google_documentation_agent.marketplace.repository import EntitlementRepository

logger = logging.getLogger(__name__)

PROCUREMENT_API_BASE = "https://cloudcommerceprocurement.googleapis.com/v1"


class ProcurementValidationError(ValueError):
    """Raised when an account or order is not valid for DCR."""


class ProcurementApiClientProtocol(Protocol):
    """Minimal interface required for procurement validation."""

    async def get_account(self, account_id: str) -> dict[str, Any]: ...

    async def get_entitlement(self, entitlement_id: str) -> dict[str, Any]: ...


class ProcurementApiClient:
    """Google Commerce Procurement API client using Application Default Credentials."""

    async def get_account(self, account_id: str) -> dict[str, Any]:
        """Return a procurement account."""
        project = get_settings().google_cloud_project
        if not project:
            raise ProcurementValidationError("GOOGLE_CLOUD_PROJECT is not configured")
        return await self._request(
            f"{PROCUREMENT_API_BASE}/providers/{project}/accounts/{account_id}"
        )

    async def get_entitlement(self, entitlement_id: str) -> dict[str, Any]:
        """Return a procurement entitlement."""
        project = get_settings().google_cloud_project
        if not project:
            raise ProcurementValidationError("GOOGLE_CLOUD_PROJECT is not configured")
        return await self._request(
            f"{PROCUREMENT_API_BASE}/providers/{project}/entitlements/{entitlement_id}"
        )

    async def _request(self, url: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=await self._headers(), timeout=30)
        except httpx.RequestError as error:
            raise ProcurementValidationError("Unable to contact the Procurement API") from error
        if response.status_code != 200:
            raise ProcurementValidationError(
                f"Procurement API returned HTTP {response.status_code}"
            )
        return response.json()

    @staticmethod
    async def _headers() -> dict[str, str]:
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        credentials.refresh(google.auth.transport.requests.Request())
        token = credentials.token
        if not token:
            raise ProcurementValidationError(
                "Application Default Credentials did not provide a token"
            )
        return {"Authorization": f"Bearer {token}"}


class ProcurementService:
    """Process procurement events and validate Marketplace orders."""

    _STATE_BY_EVENT = {
        ProcurementEventType.ENTITLEMENT_CREATION_REQUESTED: EntitlementState.PENDING_APPROVAL,
        ProcurementEventType.ENTITLEMENT_ACTIVE: EntitlementState.ACTIVE,
        ProcurementEventType.ENTITLEMENT_RENEWED: EntitlementState.ACTIVE,
        ProcurementEventType.ENTITLEMENT_OFFER_ACCEPTED: EntitlementState.ACTIVE,
        ProcurementEventType.ENTITLEMENT_PLAN_CHANGED: EntitlementState.ACTIVE,
        ProcurementEventType.ENTITLEMENT_PENDING_CANCELLATION: (
            EntitlementState.PENDING_CANCELLATION
        ),
        ProcurementEventType.ENTITLEMENT_CANCELLING: EntitlementState.PENDING_CANCELLATION,
        ProcurementEventType.ENTITLEMENT_CANCELLATION_REVERTED: EntitlementState.ACTIVE,
        ProcurementEventType.ENTITLEMENT_CANCELLED: EntitlementState.CANCELLED,
        ProcurementEventType.ENTITLEMENT_DELETED: EntitlementState.DELETED,
    }

    def __init__(
        self,
        repository: EntitlementRepository | None = None,
        api_client: ProcurementApiClientProtocol | None = None,
    ) -> None:
        self._repository = repository or EntitlementRepository()
        self._api_client = api_client or ProcurementApiClient()
        self._settings = get_settings()

    async def process_event(self, event: ProcurementEvent) -> Entitlement | None:
        """Persist an idempotent entitlement state transition."""
        if event.entitlement is None:
            logger.info("Ignoring account-only procurement event %s", event.event_id)
            return None

        entitlement_info = event.entitlement
        if self._settings.marketplace_product:
            product = entitlement_info.product or ""
            product_id = product.removeprefix("products/")
            if product_id and product_id != self._settings.marketplace_product:
                logger.info("Ignoring procurement event for another product")
                return None

        existing = await self._repository.get(entitlement_info.id)
        entitlement = existing or Entitlement(
            id=entitlement_info.id,
            account_id=event.account.id if event.account else "",
            provider_id=event.provider_id,
            product_id=entitlement_info.product,
        )
        if event.account and not entitlement.account_id:
            entitlement.account_id = event.account.id
        if entitlement_info.product:
            entitlement.product_id = entitlement_info.product
        if entitlement_info.new_plan:
            entitlement.plan = entitlement_info.new_plan

        next_state = self._STATE_BY_EVENT.get(event.event_type)
        if next_state is not None:
            entitlement.state = next_state
        if event.event_type == ProcurementEventType.ENTITLEMENT_CANCELLATION_REVERTED:
            entitlement.cancellation_reason = None
        elif entitlement_info.cancellation_reason:
            entitlement.cancellation_reason = entitlement_info.cancellation_reason

        if entitlement_info.new_offer_start_time:
            entitlement.offer_start_time = self._parse_time(entitlement_info.new_offer_start_time)
        if entitlement_info.new_offer_end_time:
            entitlement.offer_end_time = self._parse_time(entitlement_info.new_offer_end_time)

        return await self._repository.upsert(entitlement)

    async def validate_registration(self, account_id: str, order_id: str) -> None:
        """Require an active account and active matching entitlement."""
        try:
            account = await self._api_client.get_account(account_id)
            entitlement = await self._api_client.get_entitlement(order_id)
        except ProcurementValidationError:
            raise
        except Exception as error:
            raise ProcurementValidationError(
                "Unable to validate Marketplace procurement state"
            ) from error

        if account.get("state") != "ACCOUNT_ACTIVE":
            raise ProcurementValidationError("Marketplace account is not active")
        if entitlement.get("state") != "ENTITLEMENT_ACTIVE":
            raise ProcurementValidationError("Marketplace entitlement is not active")

        account_ref = str(entitlement.get("account", ""))
        if not account_ref.endswith(f"/accounts/{account_id}") and account_ref != account_id:
            raise ProcurementValidationError("Marketplace account does not own the order")

    @staticmethod
    def _parse_time(value: str) -> datetime:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))


_procurement_service: ProcurementService | None = None


def get_procurement_service() -> ProcurementService:
    """Return the process-wide procurement service."""
    global _procurement_service
    if _procurement_service is None:
        _procurement_service = ProcurementService()
    return _procurement_service
