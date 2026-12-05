"""SQLAlchemy models for Marketplace Handler state."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, TIMESTAMP, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from google_documentation_agent.db.base import Base


class MarketplaceEntitlementModel(Base):
    """Persisted Marketplace entitlement/order state."""

    __tablename__ = "marketplace_entitlements"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(255), nullable=False)
    product_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    plan: Mapped[str | None] = mapped_column(String(255), nullable=True)
    state: Mapped[str] = mapped_column(String(50), nullable=False)
    usage_reporting_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    offer_start_time: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    offer_end_time: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DCRClientModel(Base):
    """Persisted, idempotent DCR client registration."""

    __tablename__ = "dcr_clients"

    order_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    client_secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    redirect_uris: Mapped[list[str]] = mapped_column(JSON, default=list)
    grant_types: Mapped[list[str]] = mapped_column(JSON, default=list)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now()
    )
