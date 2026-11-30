from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN


@dataclass(frozen=True)
class SymbolRules:
    symbol: str
    min_qty: Decimal = Decimal("0")
    max_qty: Decimal = Decimal("0")
    step_size: Decimal = Decimal("0")
    min_notional: Decimal = Decimal("0")
    tick_size: Decimal = Decimal("0")

    def normalize_quantity(self, quantity: Decimal) -> Decimal:
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if self.step_size > 0:
            quantity = (quantity / self.step_size).to_integral_value(rounding=ROUND_DOWN) * self.step_size
        if self.min_qty > 0 and quantity < self.min_qty:
            raise ValueError(f"quantity below minQty for {self.symbol}")
        if self.max_qty > 0 and quantity > self.max_qty:
            raise ValueError(f"quantity above maxQty for {self.symbol}")
        return quantity

    def validate_notional(self, quantity: Decimal, price: Decimal) -> None:
        if price <= 0:
            raise ValueError("price must be positive")
        if self.min_notional > 0 and quantity * price < self.min_notional:
            raise ValueError(f"notional below minimum for {self.symbol}")
