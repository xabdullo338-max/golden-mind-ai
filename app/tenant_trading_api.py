from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .tenant_auth import TenantPrincipal
from .tenant_db import TenantDatabase
from .tenant_dependencies import require_tenant_scope
from .tenant_trading import TenantTradingError, TenantTradingService

router = APIRouter(prefix="/tenant", tags=["tenant-trading"])


def _service(request: Request) -> TenantTradingService:
    database: TenantDatabase | None = getattr(request.app.state, "tenant_database", None)
    if database is None or not database.is_connected:
        raise HTTPException(status_code=503, detail="Tenant database is unavailable")
    return TenantTradingService(database)


class StrategyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    strategy_key: str = Field(min_length=2, max_length=64)
    config: dict = Field(default_factory=dict)


class BotCreate(BaseModel):
    broker_account_id: str = Field(min_length=36, max_length=36)
    strategy_id: str = Field(min_length=36, max_length=36)
    mode: str = Field(pattern="^(PAPER|TESTNET)$")


class OrderIntentCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=128)
    client_order_id: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=5, max_length=20)
    side: str = Field(pattern="^(BUY|SELL)$")
    order_type: str = Field(pattern="^(MARKET|LIMIT)$")
    quantity: str = Field(min_length=1, max_length=40)
    limit_price: str | None = Field(default=None, min_length=1, max_length=40)


@router.get("/strategies")
async def list_strategies(
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("strategy:read")),
):
    try:
        rows = await _service(request).list_strategies(context=principal.database_context)
    except TenantTradingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"strategies": rows}


@router.post("/strategies", status_code=201)
async def create_strategy(
    payload: StrategyCreate,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("strategy:manage")),
):
    try:
        row = await _service(request).create_strategy(
            context=principal.database_context, actor_user_id=principal.user_id,
            name=payload.name, strategy_key=payload.strategy_key, config=payload.config,
        )
    except TenantTradingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return row


@router.post("/strategies/{strategy_id}/enable")
async def enable_strategy(
    strategy_id: str,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("strategy:manage")),
):
    try:
        row = await _service(request).set_strategy_enabled(
            context=principal.database_context, strategy_id=strategy_id,
            enabled=True, actor_user_id=principal.user_id,
        )
    except TenantTradingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return row


@router.post("/strategies/{strategy_id}/disable")
async def disable_strategy(
    strategy_id: str,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("strategy:manage")),
):
    try:
        row = await _service(request).set_strategy_enabled(
            context=principal.database_context, strategy_id=strategy_id,
            enabled=False, actor_user_id=principal.user_id,
        )
    except TenantTradingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return row


@router.post("/bots/{bot_id}/start")
async def start_bot(
    bot_id: str,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("bot:manage")),
):
    try:
        row = await _service(request).start_bot(
            context=principal.database_context, bot_id=bot_id,
        )
    except TenantTradingError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return row


@router.post("/bots/{bot_id}/stop")
async def stop_bot(
    bot_id: str,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("bot:manage")),
):
    try:
        row = await _service(request).stop_bot(
            context=principal.database_context, bot_id=bot_id,
        )
    except TenantTradingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return row


@router.get("/bots")
async def list_bots(
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("bot:read")),
):
    try:
        rows = await _service(request).list_bots(context=principal.database_context)
    except TenantTradingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"bots": rows}


@router.post("/bots", status_code=201)
async def create_bot(
    payload: BotCreate,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("bot:manage")),
):
    try:
        row = await _service(request).create_bot(
            context=principal.database_context,
            broker_account_id=payload.broker_account_id,
            strategy_id=payload.strategy_id,
            mode=payload.mode,
        )
    except TenantTradingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return row


@router.post("/bots/{bot_id}/order-intents", status_code=201)
async def create_paper_order_intent(
    bot_id: str,
    payload: OrderIntentCreate,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("trade")),
):
    try:
        row = await _service(request).create_paper_order_intent(
            context=principal.database_context,
            bot_id=bot_id,
            idempotency_key=payload.idempotency_key,
            client_order_id=payload.client_order_id,
            symbol=payload.symbol,
            side=payload.side,
            order_type=payload.order_type,
            quantity=payload.quantity,
            limit_price=payload.limit_price,
        )
    except TenantTradingError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return row
