"""Cloud SQL repository for Marketplace entitlements."""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from google_documentation_agent.db import MarketplaceEntitlementModel, get_session
from google_documentation_agent.marketplace.models import Entitlement, EntitlementState

logger = logging.getLogger(__name__)


class EntitlementRepository:
    """Persist entitlement state idempotently."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self._session_factory = session_factory or get_session

    async def get(self, entitlement_id: str) -> Entitlement | None:
        """Return an entitlement by order ID."""
        async with self._session() as session:
            result = await session.execute(
                select(MarketplaceEntitlementModel).where(
                    MarketplaceEntitlementModel.id == entitlement_id
                )
            )
            model = result.scalar_one_or_none()
            return self._to_entity(model) if model else None

    async def upsert(self, entitlement: Entitlement) -> Entitlement:
        """Insert or update an entitlement."""
        async with self._session() as session:
            result = await session.execute(
                select(MarketplaceEntitlementModel).where(
                    MarketplaceEntitlementModel.id == entitlement.id
                )
            )
            model = result.scalar_one_or_none()
            if model is None:
                model = MarketplaceEntitlementModel(
                    id=entitlement.id,
                    account_id=entitlement.account_id,
                    provider_id=entitlement.provider_id,
                )
                session.add(model)

            model.account_id = entitlement.account_id
            model.provider_id = entitlement.provider_id
            model.product_id = entitlement.product_id
            model.plan = entitlement.plan
            model.state = entitlement.state.value
            model.usage_reporting_id = entitlement.usage_reporting_id
            model.offer_start_time = entitlement.offer_start_time
            model.offer_end_time = entitlement.offer_end_time
            model.cancellation_reason = entitlement.cancellation_reason
            model.metadata_ = entitlement.metadata
            await session.flush()
            await session.refresh(model)
            return self._to_entity(model)

    def _session(self):
        return self._session_factory()

    @staticmethod
    def _to_entity(model: MarketplaceEntitlementModel) -> Entitlement:
        return Entitlement(
            id=model.id,
            account_id=model.account_id,
            provider_id=model.provider_id,
            product_id=model.product_id,
            plan=model.plan,
            state=EntitlementState(model.state),
            usage_reporting_id=model.usage_reporting_id,
            offer_start_time=model.offer_start_time,
            offer_end_time=model.offer_end_time,
            cancellation_reason=model.cancellation_reason,
            metadata=model.metadata_ or {},
        )
