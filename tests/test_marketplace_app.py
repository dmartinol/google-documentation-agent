import base64
import json

from fastapi.testclient import TestClient

from google_documentation_agent.marketplace.app import create_app
from google_documentation_agent.marketplace.models import (
    AccountInfo,
    EntitlementInfo,
    ProcurementEvent,
    ProcurementEventType,
)
from google_documentation_agent.marketplace.repository import EntitlementRepository
from google_documentation_agent.marketplace.router import get_procurement_service
from google_documentation_agent.marketplace.service import ProcurementService


class NoopProcurementApi:
    async def get_account(self, account_id: str) -> dict[str, str]:
        return {}

    async def get_entitlement(self, entitlement_id: str) -> dict[str, str]:
        return {}


def pubsub_body() -> dict[str, object]:
    event = ProcurementEvent(
        eventId="event-1",
        eventType=ProcurementEventType.ENTITLEMENT_ACTIVE,
        providerId="providers/test",
        account=AccountInfo(id="account-123"),
        entitlement=EntitlementInfo(id="order-123"),
    )
    encoded = base64.b64encode(json.dumps(event.model_dump(by_alias=True)).encode()).decode()
    return {"message": {"data": encoded, "messageId": "message-1"}, "subscription": "projects/test"}


def client(database):
    repository = EntitlementRepository()
    procurement_service = ProcurementService(repository=repository, api_client=NoopProcurementApi())
    application = create_app()
    application.dependency_overrides[get_procurement_service] = lambda: procurement_service
    return TestClient(application), repository


def test_health_and_ready(database):
    test_client, _ = client(database)

    with test_client:
        assert test_client.get("/health").status_code == 200
        assert test_client.get("/ready").json() == {"status": "ready"}


async def test_pubsub_accepts_verified_google_oidc_token(database, monkeypatch):
    test_client, repository = client(database)

    def fake_verify(token: str, request: object, audience: str) -> dict[str, str]:
        assert token == "valid-token"
        assert audience == "https://handler.example.com/pubsub"
        return {"iss": "https://accounts.google.com", "sub": "pubsub"}

    monkeypatch.setattr(
        "google_documentation_agent.marketplace.router.google_id_token.verify_oauth2_token",
        fake_verify,
    )

    with test_client:
        response = test_client.post(
            "/pubsub",
            json=pubsub_body(),
            headers={"Authorization": "Bearer valid-token"},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "orderId": "order-123", "state": "active"}
    stored = await repository.get("order-123")
    assert stored is not None


def test_pubsub_rejects_invalid_google_oidc_token(database, monkeypatch):
    test_client, _ = client(database)

    def invalid_verify(token: str, request: object, audience: str) -> dict[str, str]:
        raise ValueError("invalid token")

    monkeypatch.setattr(
        "google_documentation_agent.marketplace.router.google_id_token.verify_oauth2_token",
        invalid_verify,
    )

    with test_client:
        response = test_client.post(
            "/pubsub",
            json=pubsub_body(),
            headers={"Authorization": "Bearer invalid-token"},
        )

    assert response.status_code == 401


def test_pubsub_requires_authorization(database):
    test_client, _ = client(database)

    with test_client:
        response = test_client.post("/pubsub", json=pubsub_body())

    assert response.status_code == 401
