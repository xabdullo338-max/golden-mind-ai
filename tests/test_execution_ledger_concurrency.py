from concurrent.futures import ThreadPoolExecutor

from app.execution_ledger import ExecutionLedger


def test_concurrent_duplicate_fill_updates_apply_one_delta(tmp_path):
    ledger = ExecutionLedger(str(tmp_path / "execution-ledger.db"))

    def apply_fill(_):
        return ledger.delta(
            "same-order",
            0.75,
            account_id="account-a",
            broker="BINANCE",
        )

    with ThreadPoolExecutor(max_workers=12) as pool:
        deltas = list(pool.map(apply_fill, range(24)))

    assert sum(deltas) == 0.75
    assert deltas.count(0.75) == 1
    assert all(delta == 0.0 or delta == 0.75 for delta in deltas)


def test_same_order_id_isolated_between_accounts(tmp_path):
    ledger = ExecutionLedger(str(tmp_path / "account-isolation.db"))

    first = ledger.delta("shared-order-id", 0.4, account_id="account-a", broker="BINANCE")
    second = ledger.delta("shared-order-id", 0.4, account_id="account-b", broker="BINANCE")

    assert first == 0.4
    assert second == 0.4


def test_concurrent_duplicate_execution_fact_is_recorded_once(tmp_path):
    ledger = ExecutionLedger(str(tmp_path / "execution-facts.db"))

    def record(_):
        return ledger.record_execution(
            "000123.01",
            0.2,
            account_id="account-a",
            broker="IBKR",
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(record, range(16)))

    assert sum(delta for delta, _ in results) == 0.2
    assert sum(1 for _, inserted in results if inserted) == 1
