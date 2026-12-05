"""Client for the GMA OAuth tenant API."""

import time
from dataclasses import dataclass
from typing import Any

import httpx

from google_documentation_agent.config import get_settings


@dataclass(frozen=True)
class GMAClientResponse:
    """Credentials returned by GMA tenant creation."""

    client_id: str
    client_secret: str
    name: str


class GMAClientError(RuntimeError):
    """Raised when a GMA API operation fails."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.details = details or {}


class GMAClient:
    """Create and delete OAuth tenants through the GMA API."""

    def __init__(
        self,
        api_base_url: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        token_endpoint: str | None = None,
        client_name_prefix: str | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = get_settings()
        self._api_base_url = (api_base_url or settings.gma_api_base_url).rstrip("/") + "/"
        self._client_id = client_id or settings.gma_client_id
        self._client_secret = client_secret or settings.gma_client_secret
        self._token_endpoint = token_endpoint or settings.gma_token_endpoint
        self._client_name_prefix = client_name_prefix or settings.dcr_client_name_prefix
        self._http_client = http_client
        self._timeout = settings.gma_timeout
        self._access_token: str | None = None
        self._token_expires_at = 0.0

        if not self._client_id or not self._client_secret:
            raise ValueError("GMA client credentials are required")

    async def get_token(self) -> str:
        """Obtain and cache a GMA client-credentials access token."""
        now = time.monotonic()
        if self._access_token and now < self._token_expires_at:
            return self._access_token

        form = {
            "grant_type": "client_credentials",
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "scope": "api.iam.clients.gma",
        }
        try:
            response = await self._request("POST", self._token_endpoint, data=form)
        except httpx.RequestError as error:
            raise GMAClientError("Unable to authenticate to GMA", status_code=500) from error

        if response.status_code != 200:
            raise GMAClientError(
                "GMA authentication failed",
                status_code=response.status_code,
                details=self._error_details(response),
            )
        try:
            self._access_token = str(response.json()["access_token"])
        except (KeyError, ValueError) as error:
            raise GMAClientError("GMA authentication returned an invalid response") from error
        expires_in = response.json().get("expires_in", 300)
        self._token_expires_at = now + float(expires_in) - 30
        return self._access_token

    async def create_tenant(
        self,
        order_id: str,
        redirect_uris: list[str] | None = None,
    ) -> GMAClientResponse:
        """Create an OAuth tenant for a Marketplace order."""
        uris = redirect_uris or []
        for uri in uris:
            if not uri.startswith(("https://", "http://localhost")):
                raise GMAClientError("Redirect URIs must use HTTPS or localhost", status_code=400)

        token = await self.get_token()
        tenant_name = f"{self._client_name_prefix}{order_id}"
        try:
            response = await self._request(
                "POST",
                self._api_base_url,
                json={"name": tenant_name, "orgId": order_id, "redirectUris": uris},
                headers=self._authorized_headers(token),
            )
        except httpx.RequestError as error:
            raise GMAClientError("Unable to create a GMA tenant", status_code=500) from error

        if response.status_code != 201:
            raise GMAClientError(
                "GMA tenant creation failed",
                status_code=response.status_code,
                details=self._error_details(response),
            )
        try:
            data = response.json()
            return GMAClientResponse(
                client_id=str(data["clientId"]),
                client_secret=str(data["secret"]),
                name=str(data.get("name", tenant_name)),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise GMAClientError("GMA returned an invalid tenant response") from error

    async def delete_tenant(self, client_id: str) -> None:
        """Delete a GMA tenant; a 404 is treated as already deleted."""
        token = await self.get_token()
        try:
            response = await self._request(
                "DELETE",
                f"{self._api_base_url}{client_id}",
                headers=self._authorized_headers(token),
            )
        except httpx.RequestError as error:
            raise GMAClientError("Unable to delete a GMA tenant", status_code=500) from error
        if response.status_code not in (204, 404):
            raise GMAClientError(
                "GMA tenant deletion failed",
                status_code=response.status_code,
                details=self._error_details(response),
            )

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        if self._http_client is not None:
            return await self._http_client.request(method, url, **kwargs)
        async with httpx.AsyncClient() as client:
            return await client.request(method, url, timeout=self._timeout, **kwargs)

    @staticmethod
    def _authorized_headers(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    @staticmethod
    def _error_details(response: httpx.Response) -> dict[str, Any]:
        try:
            details = response.json()
        except ValueError:
            details = {"error": response.text}
        return details if isinstance(details, dict) else {"error": str(details)}


_gma_client: GMAClient | None = None


def get_gma_client() -> GMAClient:
    """Return the process-wide GMA client."""
    global _gma_client
    if _gma_client is None:
        _gma_client = GMAClient()
    return _gma_client
