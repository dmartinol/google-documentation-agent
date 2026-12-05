import pytest

from google_documentation_agent.marketplace.models import (
    AccountInfo,
    EntitlementInfo,
    EntitlementState,
    ProcurementEvent,
    ProcurementEventType,
)
from google_documentation_agent.marketplace.repository import EntitlementRepository
from google_documentation_agent.marketplace.service import (
    ProcurementService,
    ProcurementValidationError,
)


class FakeProcurementApi:
    def __init__(self, entitlement_account: str = "account-123") -> None:
        self.entitlement_account = entitlement_account

    async def get_account(self, account_id: str) -> dict[str, str]:
        return {"name": f"providers/test/accounts/{account_id}", "state": "ACCOUNT_ACTIVE"}

    async def get_entitlement(self, entitlement_id: str) -> dict[str, str]:
        return {
            "name": f"providers/test/entitlements/{entitlement_id}",
            "account": f"providers/test/accounts/{self.entitlement_account}",
            "state": "ENTITLEMENT_ACTIVE",
        }


def event(event_type: ProcurementEventType) -> ProcurementEvent:
    return ProcurementEvent(
        eventId="event-1",
        eventType=event_type,
        providerId="providers/test",
        account=AccountInfo(id="account-123"),
        entitlement=EntitlementInfo(
            id="order-123",
            newPlan="standard",
            product="products/product-1",
        ),
    )


@pytest.mark.parametrize(
    ("event_type", "state"),
    [
        (ProcurementEventType.ENTITLEMENT_CREATION_REQUESTED, EntitlementState.PENDING_APPROVAL),
        (ProcurementEventType.ENTITLEMENT_ACTIVE, EntitlementState.ACTIVE),
        (
            ProcurementEventType.ENTITLEMENT_PENDING_CANCELLATION,
            EntitlementState.PENDING_CANCELLATION,
        ),
        (ProcurementEventType.ENTITLEMENT_CANCELLED, EntitlementState.CANCELLED),
        (ProcurementEventType.ENTITLEMENT_DELETED, EntitlementState.DELETED),
    ],
)
async def test_procurement_state_transitions(database, event_type, state):
    repository = EntitlementRepository()
    service = ProcurementService(repository=repository, api_client=FakeProcurementApi())

    entitlement = await service.process_event(event(event_type))

    assert entitlement is not None
    assert entitlement.state == state
    assert entitlement.account_id == "account-123"
    assert entitlement.plan == "standard"
    assert entitlement.product_id == "products/product-1"


async def test_repeated_events_are_idempotent(database):
    repository = EntitlementRepository()
    service = ProcurementService(repository=repository, api_client=FakeProcurementApi())

    await service.process_event(event(ProcurementEventType.ENTITLEMENT_CREATION_REQUESTED))
    await service.process_event(event(ProcurementEventType.ENTITLEMENT_ACTIVE))
    await service.process_event(event(ProcurementEventType.ENTITLEMENT_ACTIVE))

    stored = await repository.get("order-123")
    assert stored is not None
    assert stored.state == EntitlementState.ACTIVE


async def test_dcr_validation_requires_matching_active_account_and_order(database):
    service = ProcurementService(
        repository=EntitlementRepository(),
        api_client=FakeProcurementApi(entitlement_account="other-account"),
    )

    with pytest.raises(ProcurementValidationError, match="does not own"):
        await service.validate_registration("account-123", "order-123")
