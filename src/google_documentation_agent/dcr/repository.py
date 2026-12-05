"""Cloud SQL repository for DCR clients."""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from google_documentation_agent.db import DCRClientModel, get_session
from google_documentation_agent.dcr.models import RegisteredClient

logger = logging.getLogger(__name__)


class DCRClientRepository:
    """Store and retrieve DCR registrations idempotently."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self._session_factory = session_factory or get_session

    async def get_by_order_id(self, order_id: str) -> RegisteredClient | None:
        """Return a registration by Marketplace order ID."""
        async with self._session() as session:
            result = await session.execute(
                select(DCRClientModel).where(DCRClientModel.order_id == order_id)
            )
            model = result.scalar_one_or_none()
            return self._to_entity(model) if model else None

    async def get_by_client_id(self, client_id: str) -> RegisteredClient | None:
        """Return a registration by OAuth client ID."""
        async with self._session() as session:
            result = await session.execute(
                select(DCRClientModel).where(DCRClientModel.client_id == client_id)
            )
            model = result.scalar_one_or_none()
            return self._to_entity(model) if model else None

    async def delete_by_order_id(self, order_id: str) -> bool:
        """Delete a registration by order ID."""
        async with self._session() as session:
            result = await session.execute(
                select(DCRClientModel).where(DCRClientModel.order_id == order_id)
            )
            model = result.scalar_one_or_none()
            if model is None:
                return False
            await session.delete(model)
            return True

    async def create(
        self,
        client_id: str,
        client_secret_encrypted: str,
        order_id: str,
        account_id: str,
        redirect_uris: list[str] | None = None,
        grant_types: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> RegisteredClient:
        """Create a registration and return the winner of any duplicate race."""
        try:
            async with self._session() as session:
                model = DCRClientModel(
                    client_id=client_id,
                    client_secret_encrypted=client_secret_encrypted,
                    order_id=order_id,
                    account_id=account_id,
                    redirect_uris=redirect_uris or [],
                    grant_types=grant_types
                    or ["authorization_code", "refresh_token", "client_credentials"],
                    metadata_=metadata or {},
                )
                session.add(model)
                await session.flush()
                await session.refresh(model)
                return self._to_entity(model)
        except IntegrityError:
            existing = await self.get_by_order_id(order_id)
            if existing is None:
                raise
            logger.info("Returning existing DCR registration for order %s", order_id)
            return existing

    def _session(self):
        return self._session_factory()

    @staticmethod
    def _to_entity(model: DCRClientModel) -> RegisteredClient:
        return RegisteredClient(
            client_id=model.client_id,
            client_secret_encrypted=model.client_secret_encrypted,
            order_id=model.order_id,
            account_id=model.account_id,
            redirect_uris=model.redirect_uris or [],
            grant_types=model.grant_types or [],
            created_at=model.created_at,
            metadata=model.metadata_ or {},
        )
