"""HTTP routes for the Google Marketplace Handler."""

import asyncio
import base64
import binascii
import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from google.auth import exceptions as google_auth_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from pydantic import BaseModel, ConfigDict, Field

from google_documentation_agent.config import get_settings
from google_documentation_agent.dcr import (
    DCRRequest,
    DCRService,
    GMAClientError,
    InvalidSoftwareStatementError,
    UnapprovedSoftwareStatementError,
    get_dcr_service,
)
from google_documentation_agent.marketplace.models import ProcurementEvent
from google_documentation_agent.marketplace.service import (
    ProcurementService,
    get_procurement_service,
)

router = APIRouter(tags=["Google Marketplace"])


class PubSubMessage(BaseModel):
    """Google Pub/Sub push message envelope."""

    model_config = ConfigDict(populate_by_name=True)

    data: str
    message_id: str = Field(default="", alias="messageId")
    publish_time: str = Field(default="", alias="publishTime")


class PubSubPushRequest(BaseModel):
    """Google Pub/Sub push request body."""

    message: PubSubMessage
    subscription: str = ""


async def verify_pubsub_token(request: Request) -> None:
    """Verify the Google-signed OIDC token supplied by a Pub/Sub push."""
    settings = get_settings()
    if not settings.pubsub_audience:
        raise HTTPException(status_code=503, detail="Pub/Sub audience is not configured")

    authorization = request.headers.get("Authorization")
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Pub/Sub OIDC bearer token")
    token = authorization.removeprefix("Bearer ")
    try:
        await asyncio.to_thread(
            google_id_token.verify_oauth2_token,
            token,
            google_requests.Request(),
            audience=settings.pubsub_audience,
        )
    except (ValueError, google_auth_exceptions.GoogleAuthError) as error:
        raise HTTPException(status_code=401, detail="Invalid Pub/Sub OIDC token") from error


@router.post("/dcr")
async def register_client(
    request: DCRRequest,
    service: Annotated[DCRService, Depends(get_dcr_service)],
) -> JSONResponse:
    """Register an OAuth client from a Google software_statement."""
    try:
        response = await service.register(request.software_statement)
    except InvalidSoftwareStatementError as error:
        return JSONResponse(
            status_code=400,
            content={"error": "invalid_software_statement", "error_description": str(error)},
        )
    except UnapprovedSoftwareStatementError as error:
        return JSONResponse(
            status_code=400,
            content={"error": "unapproved_software_statement", "error_description": str(error)},
        )
    except GMAClientError as error:
        return JSONResponse(
            status_code=502,
            content={"error": "server_error", "error_description": str(error)},
        )
    return JSONResponse(status_code=201, content=response.model_dump(mode="json"))


@router.post("/pubsub", dependencies=[Depends(verify_pubsub_token)])
async def receive_pubsub_event(
    request: PubSubPushRequest,
    service: Annotated[ProcurementService, Depends(get_procurement_service)],
) -> JSONResponse:
    """Receive and persist an authenticated Marketplace procurement event."""
    try:
        decoded = base64.b64decode(request.message.data, validate=True).decode("utf-8")
        data: dict[str, Any] = json.loads(decoded)
        event = ProcurementEvent.model_validate(data)
    except (binascii.Error, UnicodeError, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=400, detail="Invalid Pub/Sub event payload") from error

    try:
        entitlement = await service.process_event(event)
    except Exception as error:
        raise HTTPException(status_code=500, detail="Event processing failed") from error

    if entitlement is None:
        return JSONResponse(content={"status": "ignored"})
    return JSONResponse(
        content={"status": "ok", "orderId": entitlement.id, "state": entitlement.state}
    )


@router.get("/health")
async def health() -> dict[str, str]:
    """Return handler liveness."""
    return {"status": "ok"}


@router.get("/ready")
async def ready() -> dict[str, str]:
    """Return readiness after checking Cloud SQL connectivity."""
    from google_documentation_agent.db import get_engine

    try:
        engine = get_engine()
        async with engine.connect() as connection:
            await connection.exec_driver_sql("SELECT 1")
    except Exception as error:
        raise HTTPException(status_code=503, detail="Database is unavailable") from error
    return {"status": "ready"}
