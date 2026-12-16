import pytest
from decimal import Decimal
from uuid import uuid4

from app.tenant_db import TenantContext
from app.tenant_orders import TenantOrderError, TenantOrderService

TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"
BOT = str(uuid4())


class FakeConnection:
    def __init__(self):
        self.eligible = True
        self.intents = {}
        self.outbox = []

    async def fetchrow(self, query, *args):
        sql = " ".join(query.split())
        if "FROM bot_instances b" in sql:
            return {"id": BOT} if self.eligible else None
        if sql.startswith("INSERT INTO order_intents"):
            key = args[2]
            if key in self.intents or any(
                item["client_order_id"] == args[3] for item in self.intents.values()
            ):
                return None
            row = {
                "id": uuid4(), "tenant_id": TENANT, "bot_id": args[1],
                "client_order_id": args[3], "symbol": args[4], "side": args[5],
                "order_type": args[6], "quantity": args[7], "limit_price": args[8],
                "status": "accepted",
            }
            self.intents[key] = row
            return row
        if sql.startswith("SELECT id, tenant_id, bot_id, client_order_id"):
            return self.intents.get(args[1])
        return None

    async def execute(self, query, *args):
        self.outbox.append(" ".join(query.split()))
        return "INSERT 0 1"


class FakeDatabase:
    def __init__(self):
        self.connection = FakeConnection()

    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def tenant_transaction(self, context):
        yield self.connection


@pytest.fixture
def service():
    db = FakeDatabase()
    return TenantOrderService(db), db


def payload(**overrides):
    values = {
        "context": TenantContext(TENANT), "bot_id": BOT,
        "idempotency_key": "request-0001", "client_order_id": "client-0001",
        "symbol": "BTCUSDT", "side": "BUY", "order_type": "LIMIT",
        "quantity": Decimal("0.001"), "limit_price": Decimal("65000.25"),
    }
    values.update(overrides)
    return values


@pytest.mark.asyncio
async def test_paper_order_intent_is_accepted_and_outboxed_once(service):
    api, db = service
    result = await api.create_paper_intent(**payload())
    assert result.status == "accepted"
    assert result.symbol == "BTCUSDT"
    assert result.idempotent_replay is False
    assert len(db.connection.outbox) == 1
    assert "paper.order_intent_accepted" in db.connection.outbox[0]


@pytest.mark.asyncio
async def test_same_idempotency_key_replays_without_duplicate_outbox(service):
    api, db = service
    first = await api.create_paper_intent(**payload())
    second = await api.create_paper_intent(**payload())
    assert first.intent_id == second.intent_id
    assert second.idempotent_replay is True
    assert len(db.connection.outbox) == 1


@pytest.mark.asyncio
async def test_idempotency_key_cannot_be_reused_for_different_order(service):
    api, _ = service
    await api.create_paper_intent(**payload())
    with pytest.raises(TenantOrderError, match="different order"):
        await api.create_paper_intent(**payload(quantity=Decimal("0.002")))


@pytest.mark.asyncio
async def test_order_intent_requires_running_paper_bot(service):
    api, db = service
    db.connection.eligible = False
    with pytest.raises(TenantOrderError, match="running PAPER"):
        await api.create_paper_intent(**payload())


@pytest.mark.asyncio
async def test_order_intent_rejects_market_limit_price_and_bad_quantity(service):
    api, _ = service
    with pytest.raises(TenantOrderError, match="not allowed"):
        await api.create_paper_intent(**payload(order_type="MARKET"))
    with pytest.raises(TenantOrderError, match="positive"):
        await api.create_paper_intent(**payload(quantity=Decimal("0")))
