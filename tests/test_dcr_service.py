import pytest

from google_documentation_agent.dcr.gma_client import GMAClientResponse
from google_documentation_agent.dcr.models import GoogleClaims, GoogleJWTClaims
from google_documentation_agent.dcr.repository import DCRClientRepository
from google_documentation_agent.dcr.service import DCRService, UnapprovedSoftwareStatementError
from google_documentation_agent.marketplace.service import (
    ProcurementService,
    ProcurementValidationError,
)


class FakeJWTValidator:
    async def validate(self, software_statement: str) -> GoogleJWTClaims:
        return GoogleJWTClaims(
            iss="https://google.example.com",
            sub="account-123",
            aud="https://documentation-agent.example.com",
            iat=1,
            exp=2,
            auth_app_redirect_uris=["https://gemini.google.com/callback"],
            google=GoogleClaims(order="order-123"),
        )


class FakeProcurementService:
    def __init__(self) -> None:
        self.validated: list[tuple[str, str]] = []

    async def validate_registration(self, account_id: str, order_id: str) -> None:
        self.validated.append((account_id, order_id))


class FakeGMAClient:
    def __init__(self) -> None:
        self.created = 0
        self.deleted: list[str] = []

    async def create_tenant(self, order_id: str, redirect_uris: list[str] | None = None):
        self.created += 1
        return GMAClientResponse(
            client_id=f"client-{self.created}",
            client_secret=f"secret-{self.created}",
            name=f"google-documentation-agent-{order_id}",
        )

    async def delete_tenant(self, client_id: str) -> None:
        self.deleted.append(client_id)


async def test_dcr_is_idempotent_and_secret_is_encrypted(database):
    repository = DCRClientRepository()
    fake_gma = FakeGMAClient()
    service = DCRService(
        validator=FakeJWTValidator(),
        repository=repository,
        procurement_service=FakeProcurementService(),
        gma_client_factory=lambda: fake_gma,
    )

    first = await service.register("software-statement")
    second = await service.register("software-statement")

    assert first.client_id == second.client_id == "client-1"
    assert first.client_secret == second.client_secret == "secret-1"
    assert fake_gma.created == 1

    stored = await repository.get_by_order_id("order-123")
    assert stored is not None
    assert stored.client_secret_encrypted != "secret-1"
    assert service.decrypt_secret(stored.client_secret_encrypted) == "secret-1"


async def test_dcr_rejects_inactive_procurement_state(database):
    class InvalidProcurementService(ProcurementService):
        async def validate_registration(self, account_id: str, order_id: str) -> None:
            raise ProcurementValidationError("Marketplace entitlement is not active")

    service = DCRService(
        validator=FakeJWTValidator(),
        repository=DCRClientRepository(),
        procurement_service=InvalidProcurementService(repository=None),
        gma_client_factory=FakeGMAClient,
    )

    with pytest.raises(UnapprovedSoftwareStatementError, match="not active"):
        await service.register("software-statement")

