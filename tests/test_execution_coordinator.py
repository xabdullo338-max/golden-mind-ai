import asyncio
from app.event_bus import EventBus
from app.execution_coordinator import ExecutionCoordinator
from app.journal import TradingJournal
from app.order_lifecycle import OrderLifecycle, OrderStatus, OrderUpdate

def test_broker_update_updates_lifecycle_journal_and_event(tmp_path):
    async def run():
        bus = EventBus()
        q = bus.subscribe()
        coordinator = ExecutionCoordinator(OrderLifecycle(), TradingJournal(str(tmp_path / "db.sqlite")), bus)
        update = OrderUpdate(
            broker="BINANCE", account_id="A", client_order_id="c1",
            status=OrderStatus.FILLED, symbol="BTCUSDT",
            executed_quantity=0.01, average_price=60000, broker_order_id="42",
        )
        applied = await coordinator.broker_update(update)
        assert applied.status == OrderStatus.FILLED
        assert coordinator.journal.get_order("c1")["status"] == "FILLED"
        event = await asyncio.wait_for(q.get(), 0.1)
        assert event.event_type == "ORDER_FILLED"
    asyncio.run(run())

def test_expired_is_not_open(tmp_path):
    journal = TradingJournal(str(tmp_path / "db.sqlite"))
    journal.upsert_order(__import__("app.journal", fromlist=["JournalOrder"]).JournalOrder(
        "c1","A","BINANCE","BTCUSDT","BUY",1,"EXPIRED"
    ))
    assert journal.list_open_orders() == []


def test_protective_oco_created_publishes_dedicated_event():
    async def run():
        bus = EventBus()
        q = bus.subscribe()
        coordinator = ExecutionCoordinator(
            OrderLifecycle(),
            TradingJournal(":memory:"),
            bus,
        )
        await coordinator.protective_oco_created(
            account_id="A",
            broker="BINANCE",
            symbol="BTCUSDT",
            quantity=0.01,
            stop_price=59000.0,
            take_profit_price=61000.0,
            client_order_id="GMAI-OCO-BTCUSDT-1",
        )
        event = await asyncio.wait_for(q.get(), 0.1)
        assert event.event_type == "PROTECTIVE_OCO_CREATED"
        assert event.payload["client_order_id"] == "GMAI-OCO-BTCUSDT-1"
        assert event.payload["quantity"] == 0.01
    asyncio.run(run())


def test_terminal_fill_price_enrichment_is_applied_once(tmp_path):
    from app.position_engine import PositionEngine

    async def run():
        bus = EventBus()
        q = bus.subscribe()
        positions = PositionEngine()
        coordinator = ExecutionCoordinator(
            OrderLifecycle(),
            TradingJournal(str(tmp_path / "price-enrichment.db")),
            bus,
            positions=positions,
        )
        first = OrderUpdate(
            broker="BINANCE",
            account_id="A",
            client_order_id="late-price",
            status=OrderStatus.FILLED,
            symbol="BTCUSDT",
            side="BUY",
            executed_quantity=0.01,
        )
        await coordinator.broker_update(first)
        assert positions.get("A", "BTCUSDT").quantity == 0.0

        enriched = OrderUpdate(
            broker="BINANCE",
            account_id="A",
            client_order_id="late-price",
            status=OrderStatus.FILLED,
            symbol="BTCUSDT",
            side="BUY",
            executed_quantity=0.01,
            average_price=60000.0,
        )
        await coordinator.broker_update(enriched)
        assert positions.get("A", "BTCUSDT").quantity == 0.01
        assert positions.get("A", "BTCUSDT").average_entry == 60000.0

        # Replaying the enriched terminal event must not double the position.
        await coordinator.broker_update(enriched)
        assert positions.get("A", "BTCUSDT").quantity == 0.01

        first_event = await asyncio.wait_for(q.get(), 0.1)
        second_event = await asyncio.wait_for(q.get(), 0.1)
        assert first_event.payload["executed_quantity"] == 0.0
        assert second_event.payload["executed_quantity"] == 0.01

    asyncio.run(run())


def test_recovery_deferral_is_isolated_per_account(tmp_path):
    async def run():
        bus = EventBus()
        queue = bus.subscribe()
        coordinator = ExecutionCoordinator(
            OrderLifecycle(),
            TradingJournal(str(tmp_path / "per-account-recovery.db")),
            bus,
        )
        coordinator.begin_recovery("A")

        update_a = OrderUpdate(
            broker="BINANCE", account_id="A", client_order_id="deferred-A",
            status=OrderStatus.FILLED, symbol="BTCUSDT",
            executed_quantity=0.01, average_price=60000.0,
        )
        update_b = OrderUpdate(
            broker="BINANCE", account_id="B", client_order_id="immediate-B",
            status=OrderStatus.FILLED, symbol="ETHUSDT",
            executed_quantity=0.02, average_price=3000.0,
        )

        await coordinator.broker_update(update_a)
        assert coordinator.lifecycle.get("deferred-A", "A", "BINANCE") is None

        await coordinator.broker_update(update_b)
        assert coordinator.lifecycle.get("immediate-B", "B", "BINANCE") is not None
        event = await asyncio.wait_for(queue.get(), 0.1)
        assert event.account_id == "B"

        await coordinator.end_recovery("A", flush_deferred=True)
        assert coordinator.lifecycle.get("deferred-A", "A", "BINANCE") is not None
        event = await asyncio.wait_for(queue.get(), 0.1)
        assert event.account_id == "A"

    asyncio.run(run())
