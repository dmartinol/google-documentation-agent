import time

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from google_documentation_agent.dcr.google_jwt import (
    GOOGLE_DCR_ISSUER,
    GoogleCertificateCache,
    GoogleJWTValidator,
    SoftwareStatementError,
)


def make_key_pair() -> tuple[bytes, str]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return private_pem, public_pem


def make_token(private_pem: bytes, *, issuer: str = GOOGLE_DCR_ISSUER) -> str:
    now = int(time.time())
    claims = {
        "iss": issuer,
        "sub": "procurement-account",
        "aud": "https://documentation-agent.example.com",
        "iat": now,
        "exp": now + 300,
        "auth_app_redirect_uris": ["https://gemini.google.com/callback"],
        "google": {"order": "order-123"},
    }
    return jwt.encode(claims, private_pem, algorithm="RS256", headers={"kid": "test-key"})


async def test_valid_software_statement_is_parsed():
    private_pem, public_pem = make_key_pair()
    cache = GoogleCertificateCache(certificates={"test-key": public_pem})
    validator = GoogleJWTValidator(
        expected_audience="https://documentation-agent.example.com",
        certificate_cache=cache,
    )

    claims = await validator.validate(make_token(private_pem))

    assert claims.order_id == "order-123"
    assert claims.account_id == "procurement-account"
    assert claims.auth_app_redirect_uris == ["https://gemini.google.com/callback"]


async def test_injected_certificates_are_used_without_refresh(monkeypatch):
    _, public_pem = make_key_pair()
    cache = GoogleCertificateCache(certificates={"test-key": public_pem})

    async def fail_refresh():
        raise AssertionError("Injected certificates must not trigger a refresh")

    monkeypatch.setattr(cache, "_fetch_certificates", fail_refresh)

    assert await cache.get_public_key("test-key") == public_pem


async def test_software_statement_rejects_wrong_issuer():
    private_pem, public_pem = make_key_pair()
    cache = GoogleCertificateCache(certificates={"test-key": public_pem})
    validator = GoogleJWTValidator(
        expected_audience="https://documentation-agent.example.com",
        certificate_cache=cache,
    )

    try:
        await validator.validate(make_token(private_pem, issuer="https://attacker.example.com"))
    except SoftwareStatementError as error:
        assert "issuer" in str(error)
    else:
        raise AssertionError("Expected issuer validation to fail")


async def test_software_statement_rejects_wrong_audience():
    private_pem, public_pem = make_key_pair()
    cache = GoogleCertificateCache(certificates={"test-key": public_pem})
    validator = GoogleJWTValidator(
        expected_audience="https://other.example.com",
        certificate_cache=cache,
    )

    try:
        await validator.validate(make_token(private_pem))
    except SoftwareStatementError as error:
        assert "Invalid Google software_statement" in str(error)
    else:
        raise AssertionError("Expected audience validation to fail")
