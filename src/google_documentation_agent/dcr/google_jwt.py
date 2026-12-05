"""Validation of Google-signed DCR software statements."""

import asyncio
import time
from typing import Any

import httpx
import jwt
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from jwt.exceptions import InvalidTokenError

from google_documentation_agent.config import get_settings
from google_documentation_agent.dcr.models import GoogleJWTClaims

GOOGLE_DCR_ISSUER = (
    "https://www.googleapis.com/service_accounts/v1/metadata/x509/"
    "cloud-agentspace@system.gserviceaccount.com"
)


class SoftwareStatementError(ValueError):
    """Raised when a software_statement is not a valid Google statement."""


class GoogleCertificateCache:
    """Cache Google X.509 certificates used by the DCR signer."""

    def __init__(
        self,
        cert_url: str = GOOGLE_DCR_ISSUER,
        cache_ttl: int = 3600,
        certificates: dict[str, str] | None = None,
    ) -> None:
        self._cert_url = cert_url
        self._cache_ttl = cache_ttl
        self._certificates = dict(certificates or {})
        self._last_fetch = 0.0
        self._lock = asyncio.Lock()
        if certificates:
            self._last_fetch = time.monotonic()

    async def get_public_key(self, kid: str) -> str | None:
        """Return the public key for a JWT key ID."""
        await self._ensure_fresh()
        return self._certificates.get(kid)

    async def force_refresh(self) -> None:
        """Invalidate the cache and fetch certificates."""
        self._last_fetch = 0.0
        await self._ensure_fresh()

    async def _ensure_fresh(self) -> None:
        if self._certificates and time.monotonic() - self._last_fetch < self._cache_ttl:
            return
        async with self._lock:
            if self._certificates and time.monotonic() - self._last_fetch < self._cache_ttl:
                return
            await self._fetch_certificates()

    async def _fetch_certificates(self) -> None:
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(self._cert_url, timeout=10)
                response.raise_for_status()
                certificate_data: dict[str, str] = response.json()
        except httpx.HTTPError as error:
            if not self._certificates:
                raise SoftwareStatementError("Unable to retrieve Google certificates") from error
            self._last_fetch = time.monotonic()
            return

        parsed: dict[str, str] = {}
        for kid, certificate_pem in certificate_data.items():
            certificate = x509.load_pem_x509_certificate(certificate_pem.encode())
            public_key = certificate.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            parsed[kid] = public_key.decode()
        self._certificates = parsed
        self._last_fetch = time.monotonic()


class GoogleJWTValidator:
    """Validate Google software_statement JWT signatures and claims."""

    def __init__(
        self,
        expected_audience: str | None = None,
        certificate_cache: GoogleCertificateCache | None = None,
    ) -> None:
        self._expected_audience = expected_audience or get_settings().dcr_expected_audience
        self._certificate_cache = certificate_cache or GoogleCertificateCache()

    async def validate(self, software_statement: str) -> GoogleJWTClaims:
        """Validate a Google software_statement and return its claims."""
        if not self._expected_audience:
            raise SoftwareStatementError("DCR expected audience is not configured")

        try:
            header: dict[str, Any] = jwt.get_unverified_header(software_statement)
        except InvalidTokenError as error:
            raise SoftwareStatementError("Invalid JWT format") from error

        if header.get("alg") != "RS256":
            raise SoftwareStatementError("software_statement must use RS256")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise SoftwareStatementError("software_statement header is missing kid")

        public_key = await self._certificate_cache.get_public_key(kid)
        if public_key is None:
            await self._certificate_cache.force_refresh()
            public_key = await self._certificate_cache.get_public_key(kid)
        if public_key is None:
            raise SoftwareStatementError("Unknown Google signing key")

        try:
            claims: dict[str, Any] = jwt.decode(
                software_statement,
                public_key,
                algorithms=["RS256"],
                audience=self._expected_audience,
                options={"require": ["iss", "sub", "aud", "iat", "exp"]},
            )
        except InvalidTokenError as error:
            raise SoftwareStatementError("Invalid Google software_statement") from error

        if claims.get("iss") != GOOGLE_DCR_ISSUER:
            raise SoftwareStatementError("Invalid Google software_statement issuer")
        try:
            return GoogleJWTClaims(**claims)
        except Exception as error:
            raise SoftwareStatementError("Invalid Google software_statement claims") from error


_validator: GoogleJWTValidator | None = None


def get_google_jwt_validator() -> GoogleJWTValidator:
    """Return the process-wide JWT validator."""
    global _validator
    if _validator is None:
        _validator = GoogleJWTValidator()
    return _validator
