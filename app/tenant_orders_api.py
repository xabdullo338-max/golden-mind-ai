from __future__ import annotations

from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .tenant_auth import TenantPrincipal
from .tenant_db import TenantDatabase
from .tenant_dependencies import require_tenant_scope
from .tenant_orders import TenantOrderError, TenantOrderService

router = APIRouter(prefix="/tenant", tags=["tenant-orders"])


class PaperOrderIntentCreate(BaseModel):
    bot_id: str = Field(min_length=36, max_length=36)
    idempotency_key: str = Field(min_length=8, max_length=128)
    client_order_id: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=5, max_length=20)
    side: str = Field(pattern="^(BUY|SELL)$")
    order_type: str = Field(pattern="^(MARKET|LIMIT)$")
    quantity: Decimal = Field(gt=0)
    limit_price: Decimal | None = Field(default=None, gt=0)


@router.post("/paper/order-intents", status_code=201)
async def create_paper_order_intent(
    payload: PaperOrderIntentCreate,
    request: Request,
    principal: TenantPrincipal = Depends(require_tenant_scope("bot:manage")),
):
    database: TenantDatabase | None = getattr(request.app.state, "tenant_database", None)
    if database is None or not database.is_connected:
        raise HTTPException(status_code=503, detail="Tenant database is unavailable")
    try:
        result = await TenantOrderService(database).create_paper_intent(
            context=principal.database_context, bot_id=payload.bot_id,
            idempotency_key=payload.idempotency_key,
            client_order_id=payload.client_order_id, symbol=payload.symbol,
            side=payload.side, order_type=payload.order_type,
            quantity=payload.quantity, limit_price=payload.limit_price,
        )
    except TenantOrderError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return result
