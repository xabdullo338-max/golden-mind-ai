from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .brokers.binance import BinanceAdapter, BinanceAPIError
from .tenant_auth import TenantPrincipal
from .tenant_broker_accounts import BrokerAccountError, TenantBrokerAccountService
from .tenant_db import TenantDatabase
from .tenant_dependencies import require_tenant_scope

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/tenant/broker-accounts", tags=["tenant-broker-accounts"])
TESTNET_BASE_URL = "https://testnet.binance.vision"


class BrokerAccountCreate(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    environment: Literal["TESTNET"] = "TESTNET"
    api_key: str = Field(min_length=16, max_length=256)
    api_secret: str = Field(min_length=16, max_length=256)


class BrokerCredentialRotate(BaseModel):
    api_key: str = Field(min_length=16, max_length=256)
    api_secret: str = Field(min_length=16, max_length=256)


def _service(request: Request) -> TenantBrokerAccountService:
    database: TenantDatabase | None = getattr(request.app.state, "tenant_database", None)
    if database is None or not database.is_connected:
        raise HTTPException(status_code=503, detail="Tenant database is unavailable")
    return TenantBrokerAccountService(database)


@router.get("")
async def list_broker_accounts(
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("broker:read")),
):
    try:
        rows = await _service(request).list_metadata(context=principal.database_context)
    except BrokerAccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"accounts": rows}


class PaperAccountCreate(BaseModel):
    label: str = Field(min_length=1, max_length=80)


@router.post("/paper", status_code=201)
async def create_paper_broker_account(
    payload: PaperAccountCreate,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("broker:manage")),
):
    try:
        result = await _service(request).create_paper_account(
            context=principal.database_context,
            actor_user_id=principal.user_id,
            label=payload.label,
        )
    except BrokerAccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@router.post("", status_code=201)
async def create_broker_account(
    payload: BrokerAccountCreate,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("broker:manage")),
):
    try:
        result = await _service(request).create(
            context=principal.database_context,
            actor_user_id=principal.user_id,
            label=payload.label,
            environment=payload.environment,
            api_key=payload.api_key,
            api_secret=payload.api_secret,
        )
    except BrokerAccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result



@router.post("/{account_id}/rotate-credentials")
async def rotate_testnet_credentials(
    account_id: str,
    payload: BrokerCredentialRotate,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("broker:manage")),
):
    try:
        result = await _service(request).rotate_testnet_credentials(
            context=principal.database_context,
            account_id=account_id,
            actor_user_id=principal.user_id,
            api_key=payload.api_key,
            api_secret=payload.api_secret,
        )
    except BrokerAccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@router.post("/{account_id}/disable")
async def disable_broker_account(
    account_id: str,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("broker:manage")),
):
    try:
        disabled = await _service(request).disable(
            context=principal.database_context,
            account_id=account_id,
            actor_user_id=principal.user_id,
        )
    except BrokerAccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not disabled:
        raise HTTPException(status_code=404, detail="Broker account not found or already disabled")
    return {"account_id": account_id, "status": "disabled"}

@router.post("/{account_id}/verify")
async def verify_testnet_account(
    account_id: str,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("broker:manage")),
):
    service = _service(request)
    try:
        credential = await service.get_pending_testnet_credential(
            context=principal.database_context, account_id=account_id,
        )
    except BrokerAccountError as exc:
        raise HTTPException(status_code=404, detail="Pending TESTNET account not found") from exc

    # This adapter is pinned to Binance Spot TESTNET. Verification calls only
    # the signed read-only account endpoint; it never submits/cancels orders.
    adapter = BinanceAdapter(
        account_id=credential.account_id,
        api_key=credential.api_key,
        api_secret=credential.api_secret,
        base_url=TESTNET_BASE_URL,
        mode="TESTNET",
    )
    try:
        await adapter.get_balance()
        updated = await service.set_testnet_verified(
            context=principal.database_context,
            account_id=account_id,
            actor_user_id=principal.user_id,
        )
        if not updated:
            raise HTTPException(status_code=409, detail="Account state changed; refresh and retry")
    except HTTPException:
        raise
    except (BinanceAPIError, BrokerAccountError):
        try:
            await service.set_testnet_verification_error(
                context=principal.database_context, account_id=account_id,
            )
        except Exception:
            logger.exception("Could not persist TESTNET verification failure")
        raise HTTPException(
            status_code=422,
            detail="Binance TESTNET verification failed. Check API key permissions and credentials.",
        )
    except Exception as exc:
        logger.exception("Unexpected TESTNET verification failure")
        raise HTTPException(status_code=503, detail="TESTNET verification is temporarily unavailable") from exc
    finally:
        await adapter.close()

    return {"account_id": account_id, "status": "verified", "environment": "TESTNET"}
