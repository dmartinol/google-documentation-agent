import json

import httpx

from google_documentation_agent.dcr.gma_client import GMAClient, GMAClientError


async def test_gma_client_creates_tenant(database):
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "gma-access-token", "expires_in": 600})
        if request.method == "POST" and str(request.url).endswith("/v1/"):
            return httpx.Response(
                201,
                json={"clientId": "client-1", "secret": "secret-1", "name": "tenant-1"},
            )
        return httpx.Response(500)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = GMAClient(
            api_base_url="https://gma.example.com/v1/",
            client_id="gma-client",
            client_secret="gma-secret",
            token_endpoint="https://gma.example.com/token",
            client_name_prefix="google-documentation-agent-",
            http_client=http_client,
        )
        response = await client.create_tenant(
            "order-123",
            ["https://gemini.google.com/callback"],
        )

    assert response.client_id == "client-1"
    assert response.client_secret == "secret-1"
    assert response.name == "tenant-1"
    assert len(requests) == 2
    assert requests[1].headers["Authorization"] == "Bearer gma-access-token"
    assert json.loads(requests[1].content) == {
        "name": "google-documentation-agent-order-123",
        "orgId": "order-123",
        "redirectUris": ["https://gemini.google.com/callback"],
    }


async def test_gma_client_rejects_insecure_redirect_uri(database):
    client = GMAClient(
        api_base_url="https://gma.example.com/v1/",
        client_id="gma-client",
        client_secret="gma-secret",
        token_endpoint="https://gma.example.com/token",
    )

    try:
        await client.create_tenant("order-123", ["http://attacker.example.com/callback"])
    except GMAClientError as error:
        assert "HTTPS" in str(error)
    else:
        raise AssertionError("Expected redirect URI validation to fail")
