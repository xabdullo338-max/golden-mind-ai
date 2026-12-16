import pytest
from uuid import uuid4

from app.tenant_db import TenantContext
from app.tenant_trading import TenantTradingError, TenantTradingService

TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"
ACTOR = "a0b1c2d3-e4f5-4678-9012-123456789abc"


class FakeConnection:
    def __init__(self):
        self.account = {
            "id": uuid4(), "environment": "TESTNET", "status": "verified",
        }
        self.strategy = {"id": uuid4()}
        self.inserted_bot = None
        self.bot = None
        self.executed = []

    async def fetchrow(self, query, *args):
        sql = " ".join(query.split())
        if sql.startswith("INSERT INTO strategy_configs"):
            return {
                "id": uuid4(), "tenant_id": TENANT, "name": args[1],
                "strategy_key": args[2], "enabled": False,
            }
        if sql.startswith("UPDATE strategy_configs"):
            self.strategy["enabled"] = args[1]
            return {
                "id": self.strategy["id"], "tenant_id": TENANT,
                "name": "Hybrid", "strategy_key": "hybrid.scalp",
                "enabled": args[1],
            }
        if sql.startswith("UPDATE bot_instances b"):
            if (
                not self.bot
                or self.bot["state"] != "stopped"
                or not self.strategy.get("enabled", False)
                or self.account["status"] != "verified"
                or self.account["environment"] != self.bot["mode"]
                or self.bot["mode"] not in {"PAPER", "TESTNET"}
            ):
                return None
            self.bot["state"] = "starting"
            return self.bot
        if sql.startswith("UPDATE bot_instances"):
            if not self.bot or self.bot["state"] == "stopped":
                return None
            self.bot["state"] = "stopped"
            return self.bot
        if "FROM broker_accounts" in sql:
            if str(self.account["id"]) != args[0] or self.account["status"] != "verified" or self.account["environment"] != args[1]:
                return None
            return self.account
        if "FROM strategy_configs WHERE id=" in sql:
            return self.strategy if str(self.strategy["id"]) == args[0] else None
        if sql.startswith("INSERT INTO bot_instances"):
            self.inserted_bot = {
                "id": uuid4(), "tenant_id": TENANT,
                "broker_account_id": self.account["id"],
                "strategy_config_id": self.strategy["id"] if args[2] else None,
                "mode": args[3], "state": "stopped",
            }
            self.bot = self.inserted_bot
            return self.inserted_bot
        return None

    async def fetch(self, query, *args):
        return []

    async def execute(self, query, *args):
        self.executed.append(" ".join(query.split()))
        return "INSERT 0 1"


class FakeDatabase:
    def __init__(self):
        self.connection = FakeConnection()
        self.contexts = []

    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def tenant_transaction(self, context):
        self.contexts.append(context.validated())
        yield self.connection


@pytest.fixture
def service():
    db = FakeDatabase()
    return TenantTradingService(db), db


@pytest.mark.asyncio
async def test_strategy_created_disabled_by_default_and_tenant_scoped(service):
    api, db = service
    result = await api.create_strategy(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        name="Hybrid scalp", strategy_key="hybrid.scalp",
        config={"risk": "low", "symbols": ["BTCUSDT"]},
    )
    assert result.enabled is False
    assert result.tenant_id == TENANT
    assert db.contexts[0].tenant_id == TENANT


@pytest.mark.asyncio
async def test_invalid_strategy_key_rejected(service):
    api, db = service
    with pytest.raises(TenantTradingError, match="strategy key"):
        await api.create_strategy(
            context=TenantContext(TENANT), actor_user_id=ACTOR,
            name="Bad", strategy_key="Bad Key!",
            config={},
        )
    assert db.contexts == []


@pytest.mark.asyncio
async def test_bot_requires_verified_account_and_supported_mode(service):
    api, db = service
    result = await api.create_bot(
        context=TenantContext(TENANT),
        broker_account_id=str(db.connection.account["id"]),
        strategy_id=str(db.connection.strategy["id"]),
        mode="TESTNET",
    )
    assert result.state == "stopped"
    assert result.mode == "TESTNET"
    assert result.tenant_id == TENANT
    with pytest.raises(TenantTradingError, match="Only PAPER and TESTNET"):
        await api.create_bot(
            context=TenantContext(TENANT),
            broker_account_id=str(db.connection.account["id"]),
            strategy_id=None, mode="LIVE",
        )


@pytest.mark.asyncio
async def test_platform_admin_context_cannot_access_tenant_trading(service):
    api, db = service
    with pytest.raises(TenantTradingError, match="Tenant context"):
        await api.list_bots(context=TenantContext(None, platform_admin=True))
    assert db.contexts == []

@pytest.mark.asyncio
async def test_bot_start_and_stop_use_transactional_outbox_and_revoke_lease(service):
    api, db = service
    bot = await api.create_bot(
        context=TenantContext(TENANT),
        broker_account_id=str(db.connection.account["id"]),
        strategy_id=str(db.connection.strategy["id"]),
        mode="TESTNET",
    )
    await api.set_strategy_enabled(
        context=TenantContext(TENANT), strategy_id=str(db.connection.strategy["id"]),
        enabled=True, actor_user_id=ACTOR,
    )
    started = await api.start_bot(context=TenantContext(TENANT), bot_id=bot.bot_id)
    assert started.state == "starting"
    assert any("bot.start_requested" in q for q in db.connection.executed)
    stopped = await api.stop_bot(context=TenantContext(TENANT), bot_id=bot.bot_id)
    assert stopped.state == "stopped"
    assert any("DELETE FROM worker_leases" in q for q in db.connection.executed)
    assert any("bot.stop_requested" in q for q in db.connection.executed)

@pytest.mark.asyncio
async def test_disabling_strategy_stops_dependent_bots_and_revokes_leases(service):
    api, db = service
    await api.create_bot(
        context=TenantContext(TENANT),
        broker_account_id=str(db.connection.account["id"]),
        strategy_id=str(db.connection.strategy["id"]),
        mode="TESTNET",
    )
    result = await api.set_strategy_enabled(
        context=TenantContext(TENANT),
        strategy_id=str(db.connection.strategy["id"]),
        enabled=False, actor_user_id=ACTOR,
    )
    assert result.enabled is False
    assert any("UPDATE bot_instances SET state='stopped'" in q for q in db.connection.executed)
    assert any("DELETE FROM worker_leases" in q for q in db.connection.executed)


@pytest.mark.asyncio
async def test_bot_cannot_start_until_strategy_is_enabled(service):
    api, db = service
    bot = await api.create_bot(
        context=TenantContext(TENANT),
        broker_account_id=str(db.connection.account["id"]),
        strategy_id=str(db.connection.strategy["id"]),
        mode="TESTNET",
    )
    with pytest.raises(TenantTradingError, match="Bot cannot start"):
        await api.start_bot(context=TenantContext(TENANT), bot_id=bot.bot_id)
    assert db.connection.bot["state"] == "stopped"


@pytest.mark.asyncio
async def test_bot_start_rejects_account_environment_mismatch(service):
    api, db = service
    bot = await api.create_bot(
        context=TenantContext(TENANT),
        broker_account_id=str(db.connection.account["id"]),
        strategy_id=str(db.connection.strategy["id"]),
        mode="TESTNET",
    )
    await api.set_strategy_enabled(
        context=TenantContext(TENANT), strategy_id=str(db.connection.strategy["id"]),
        enabled=True, actor_user_id=ACTOR,
    )
    db.connection.account["environment"] = "PAPER"
    with pytest.raises(TenantTradingError, match="Bot cannot start"):
        await api.start_bot(context=TenantContext(TENANT), bot_id=bot.bot_id)
    assert db.connection.bot["state"] == "stopped"


@pytest.mark.asyncio
async def test_bot_requires_strategy_before_creation(service):
    api, db = service
    with pytest.raises(TenantTradingError, match="strategy is required"):
        await api.create_bot(
            context=TenantContext(TENANT),
            broker_account_id=str(db.connection.account["id"]),
            strategy_id=None,
            mode="TESTNET",
        )


class FakeOrderConnection:
    def __init__(self):
        self.eligible = True
        self.orders = {}
        self.events = []

    async def fetchrow(self, query, *args):
        sql = " ".join(query.split())
        if "FROM bot_instances b" in sql:
            return {"id": args[0], "mode": "PAPER"} if self.eligible else None
        if sql.startswith("INSERT INTO order_intents"):
            key = (args[1], args[2])
            if key in self.orders:
                return None
            row = {
                "id": uuid4(), "tenant_id": args[0], "bot_id": args[1],
                "client_order_id": args[3], "symbol": args[4], "side": args[5],
                "order_type": args[6], "quantity": args[7],
                "limit_price": args[8], "status": "queued",
            }
            self.orders[key] = row
            return row
        if sql.startswith("SELECT id, tenant_id, bot_id, client_order_id"):
            return self.orders.get((args[0], args[1]))
        return None

    async def execute(self, query, *args):
        self.events.append(" ".join(query.split()))
        return "INSERT 0 1"


class FakeOrderDatabase:
    def __init__(self):
        self.connection = FakeOrderConnection()

    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def tenant_transaction(self, context):
        yield self.connection


@pytest.mark.asyncio
async def test_paper_order_intent_is_queued_and_emits_outbox_event():
    db = FakeOrderDatabase()
    api = TenantTradingService(db)
    result = await api.create_paper_order_intent(
        context=TenantContext(TENANT), bot_id=str(uuid4()),
        idempotency_key="intent-key-0001", client_order_id="paper-0001",
        symbol="BTCUSDT", side="BUY", order_type="LIMIT",
        quantity="0.001", limit_price="65000.50",
    )
    assert result.status == "queued"
    assert result.replayed is False
    assert result.limit_price == "65000.50"
    assert any("paper.order_intent_queued" in event for event in db.connection.events)


@pytest.mark.asyncio
async def test_paper_order_intent_idempotency_replays_same_request():
    db = FakeOrderDatabase()
    api = TenantTradingService(db)
    kwargs = dict(
        context=TenantContext(TENANT), bot_id=str(uuid4()),
        idempotency_key="intent-key-0002", client_order_id="paper-0002",
        symbol="ETHUSDT", side="BUY", order_type="MARKET",
        quantity="0.02",
    )
    first = await api.create_paper_order_intent(**kwargs)
    second = await api.create_paper_order_intent(**kwargs)
    assert first.intent_id == second.intent_id
    assert first.replayed is False
    assert second.replayed is True
    assert len(db.connection.events) == 1


@pytest.mark.asyncio
async def test_paper_order_intent_rejects_idempotency_key_payload_reuse():
    db = FakeOrderDatabase()
    api = TenantTradingService(db)
    base = dict(
        context=TenantContext(TENANT), bot_id=str(uuid4()),
        idempotency_key="intent-key-0003", client_order_id="paper-0003",
        symbol="BTCUSDT", side="BUY", order_type="MARKET",
        quantity="0.001",
    )
    await api.create_paper_order_intent(**base)
    with pytest.raises(TenantTradingError, match="different order"):
        await api.create_paper_order_intent(**{**base, "quantity": "0.002"})


@pytest.mark.asyncio
async def test_paper_order_intent_rejects_ineligible_bot_and_invalid_order_fields():
    db = FakeOrderDatabase()
    api = TenantTradingService(db)
    db.connection.eligible = False
    with pytest.raises(TenantTradingError, match="not eligible"):
        await api.create_paper_order_intent(
            context=TenantContext(TENANT), bot_id=str(uuid4()),
            idempotency_key="intent-key-0004", client_order_id="paper-0004",
            symbol="BTCUSDT", side="BUY", order_type="MARKET",
            quantity="0.001",
        )
    with pytest.raises(TenantTradingError, match="positive finite limit price"):
        await api.create_paper_order_intent(
            context=TenantContext(TENANT), bot_id=str(uuid4()),
            idempotency_key="intent-key-0005", client_order_id="paper-0005",
            symbol="BTCUSDT", side="BUY", order_type="LIMIT",
            quantity="0.001", limit_price="0",
        )
