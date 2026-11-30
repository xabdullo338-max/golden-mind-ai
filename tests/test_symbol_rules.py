from decimal import Decimal

import pytest

from app.symbol_rules import SymbolRules


def test_quantity_is_rounded_down_to_step():
    rules = SymbolRules("BTCUSDT", step_size=Decimal("0.001"), min_qty=Decimal("0.001"))
    assert rules.normalize_quantity(Decimal("0.00199")) == Decimal("0.001")


def test_quantity_below_minimum_is_rejected():
    rules = SymbolRules("BTCUSDT", step_size=Decimal("0.001"), min_qty=Decimal("0.002"))
    with pytest.raises(ValueError, match="minQty"):
        rules.normalize_quantity(Decimal("0.001"))


def test_min_notional_is_enforced():
    rules = SymbolRules("BTCUSDT", min_notional=Decimal("10"))
    with pytest.raises(ValueError, match="minimum"):
        rules.validate_notional(Decimal("0.001"), Decimal("5000"))
