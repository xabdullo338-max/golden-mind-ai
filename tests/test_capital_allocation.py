import threading

import pytest

from app.capital_allocation import CapitalAllocationBook


def test_allocation_protects_reserve_and_reports_available_budget():
    book = CapitalAllocationBook()
    state = book.configure("A", 1000, allocation_pct=60)
    assert state.allocated_budget == 600
    assert state.protected_reserve == 400
    assert state.available_budget == 600


def test_allocation_requires_explicit_confirmation_to_change():
    book = CapitalAllocationBook()
    book.configure("A", 1000, allocation_amount=600)
    with pytest.raises(PermissionError):
        book.configure("A", 1000, allocation_amount=500)
    assert book.configure("A", 1000, allocation_amount=500, confirmed=True).protected_reserve == 500


def test_cannot_reduce_budget_below_reserved_and_deployed_capital():
    book = CapitalAllocationBook()
    book.configure("A", 1000, allocation_amount=600)
    book.reserve("A", "r1", 100)
    book.commit("A", "r1", "BTCUSDT")
    with pytest.raises(ValueError, match="below reserved and deployed"):
        book.configure("A", 1000, allocation_amount=99, confirmed=True)


def test_reservations_are_atomic_and_prevent_overspend():
    book = CapitalAllocationBook()
    book.configure("A", 100, allocation_amount=50)
    outcomes = []

    def reserve(i):
        try:
            book.reserve("A", f"r{i}", 10)
            outcomes.append(True)
        except ValueError:
            outcomes.append(False)

    threads = [threading.Thread(target=reserve, args=(i,)) for i in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sum(outcomes) == 5
    assert book.snapshot("A").available_budget == 0


def test_reservation_is_idempotent_but_amount_must_match():
    book = CapitalAllocationBook()
    book.configure("A", 100, allocation_amount=50)
    book.reserve("A", "same", 10)
    book.reserve("A", "same", 10)
    with pytest.raises(ValueError, match="different amount"):
        book.reserve("A", "same", 11)
    assert book.snapshot("A").reserved_notional == 10


def test_release_commit_close_and_reconcile():
    book = CapitalAllocationBook()
    book.configure("A", 100, allocation_amount=60)
    book.reserve("A", "r1", 20)
    book.commit("A", "r1", "BTCUSDT", actual_notional=18)
    assert book.snapshot("A").available_budget == 42
    book.close_position("A", "BTCUSDT")
    assert book.snapshot("A").available_budget == 60
    book.reconcile_deployed("A", {"ETHUSDT": 25})
    assert book.snapshot("A").available_budget == 35


def test_invalid_inputs_and_unknown_account_fail_closed():
    book = CapitalAllocationBook()
    with pytest.raises(ValueError):
        book.configure("A", 100, allocation_pct=0)
    with pytest.raises(KeyError):
        book.snapshot("missing")



def test_allocation_and_reservations_survive_restart(tmp_path):
    db_path = str(tmp_path / "capital.db")
    first = CapitalAllocationBook(db_path)
    first.configure("A", 100, allocation_amount=60)
    first.reserve("A", "pending-order", 15)
    first.commit("A", "pending-order", "BTCUSDT:pending-order")

    restarted = CapitalAllocationBook(db_path)
    state = restarted.snapshot("A")
    assert state.allocated_budget == 60
    assert state.deployed_notional == 15
    assert state.available_budget == 45
