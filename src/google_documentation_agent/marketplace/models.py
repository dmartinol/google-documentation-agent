"""Models for Google Cloud Marketplace procurement events."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProcurementEventType(StrEnum):
    """Marketplace procurement event types."""

    ACCOUNT_CREATION_REQUESTED = "ACCOUNT_CREATION_REQUESTED"
    ACCOUNT_ACTIVE = "ACCOUNT_ACTIVE"
    ACCOUNT_DELETED = "ACCOUNT_DELETED"
    ENTITLEMENT_CREATION_REQUESTED = "ENTITLEMENT_CREATION_REQUESTED"
    ENTITLEMENT_ACTIVE = "ENTITLEMENT_ACTIVE"
    ENTITLEMENT_RENEWED = "ENTITLEMENT_RENEWED"
    ENTITLEMENT_OFFER_ACCEPTED = "ENTITLEMENT_OFFER_ACCEPTED"
    ENTITLEMENT_PLAN_CHANGE_REQUESTED = "ENTITLEMENT_PLAN_CHANGE_REQUESTED"
    ENTITLEMENT_PLAN_CHANGED = "ENTITLEMENT_PLAN_CHANGED"
    ENTITLEMENT_PLAN_CHANGE_CANCELLED = "ENTITLEMENT_PLAN_CHANGE_CANCELLED"
    ENTITLEMENT_PENDING_CANCELLATION = "ENTITLEMENT_PENDING_CANCELLATION"
    ENTITLEMENT_CANCELLATION_REVERTED = "ENTITLEMENT_CANCELLATION_REVERTED"
    ENTITLEMENT_CANCELLING = "ENTITLEMENT_CANCELLING"
    ENTITLEMENT_CANCELLED = "ENTITLEMENT_CANCELLED"
    ENTITLEMENT_DELETED = "ENTITLEMENT_DELETED"
    ENTITLEMENT_OFFER_ENDED = "ENTITLEMENT_OFFER_ENDED"


class EntitlementState(StrEnum):
    """Local entitlement states."""

    PENDING_APPROVAL = "pending_approval"
    ACTIVE = "active"
    PENDING_CANCELLATION = "pending_cancellation"
    CANCELLED = "cancelled"
    DELETED = "deleted"


class AccountInfo(BaseModel):
    """Account fields in a procurement event."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    update_time: str | None = Field(default=None, alias="updateTime")


class EntitlementInfo(BaseModel):
    """Entitlement fields in a procurement event."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    update_time: str | None = Field(default=None, alias="updateTime")
    new_plan: str | None = Field(default=None, alias="newPlan")
    previous_plan: str | None = Field(default=None, alias="previousPlan")
    product: str | None = Field(default=None)
    new_offer_start_time: str | None = Field(default=None, alias="newOfferStartTime")
    new_offer_end_time: str | None = Field(default=None, alias="newOfferEndTime")
    cancellation_reason: str | None = Field(default=None, alias="cancellationReason")


class ProcurementEvent(BaseModel):
    """Decoded Google Marketplace Pub/Sub event."""

    model_config = ConfigDict(populate_by_name=True)

    event_id: str = Field(alias="eventId")
    event_type: ProcurementEventType = Field(alias="eventType")
    provider_id: str = Field(alias="providerId")
    account: AccountInfo | None = None
    entitlement: EntitlementInfo | None = None


class Entitlement(BaseModel):
    """Persisted Marketplace entitlement."""

    id: str
    account_id: str
    provider_id: str
    product_id: str | None = None
    plan: str | None = None
    state: EntitlementState = EntitlementState.PENDING_APPROVAL
    usage_reporting_id: str | None = None
    offer_start_time: datetime | None = None
    offer_end_time: datetime | None = None
    cancellation_reason: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
