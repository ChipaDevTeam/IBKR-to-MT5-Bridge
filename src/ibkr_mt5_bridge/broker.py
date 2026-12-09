"""Broker abstraction plus a simulated broker for tests, demos and dry runs."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from .protocol import ErrorCode, OrderType, ProtocolError, Side, TimeInForce
from .symbols import SymbolSpec

EventHandler = Callable[[str, dict[str, Any]], None]


@dataclass(frozen=True, slots=True)
class OrderIntent:
    """A broker-ready order. ``units`` are broker units (already lot-converted)."""

    ref: str  # idempotency reference (the MT5 request id, possibly suffixed)
    side: Side
    units: float
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = None
    stop_price: float | None = None
    tif: TimeInForce = TimeInForce.DAY
    sl: float | None = None
    tp: float | None = None
    comment: str = ""


@dataclass(frozen=True, slots=True)
class PositionInfo:
    ib_symbol: str
    sec_type: str
    currency: str
    units: float  # signed
    avg_cost: float
    con_id: int = 0


class Broker(Protocol):
    name: str

    @property
    def connected(self) -> bool: ...

    def set_event_handler(self, handler: EventHandler) -> None: ...
    async def connect(self) -> None: ...
    async def disconnect(self) -> None: ...
    async def submit(self, spec: SymbolSpec, intent: OrderIntent) -> str:
        """Place the order; return the broker's order id. Fills arrive via the event handler."""
        ...

    async def positions(self) -> list[PositionInfo]: ...


class SimBroker:
    """In-memory broker. Market orders fill instantly at ``price_for(symbol)`` (default 100).

    Used by the test-suite, by ``mode = "sim"``, and for trying the EA with no IBKR at all.
    """

    name = "sim"

    def __init__(self, price_for: Callable[[str], float] | None = None) -> None:
        self._price_for = price_for or (lambda _s: 100.0)
        self._handler: EventHandler = lambda _r, _e: None
        self._positions: dict[tuple[str, str], PositionInfo] = {}
        self._ids = itertools.count(1)
        self._connected = False
        self.submitted: list[tuple[SymbolSpec, OrderIntent]] = []
        self.fail_next: ProtocolError | None = None

    @property
    def connected(self) -> bool:
        return self._connected

    def set_event_handler(self, handler: EventHandler) -> None:
        self._handler = handler

    async def connect(self) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    async def submit(self, spec: SymbolSpec, intent: OrderIntent) -> str:
        if not self._connected:
            raise ProtocolError(ErrorCode.NOT_CONNECTED, "simulated broker is disconnected")
        if self.fail_next is not None:
            err, self.fail_next = self.fail_next, None
            raise err
        self.submitted.append((spec, intent))
        order_id = f"SIM-{next(self._ids)}"
        if intent.order_type is OrderType.MARKET:
            price = self._price_for(spec.ib_symbol)
            self._apply_fill(spec, intent, price)
            self._handler(
                intent.ref,
                {
                    "status": "Filled",
                    "filled": intent.units,
                    "remaining": 0.0,
                    "avg_price": price,
                    "broker_order_id": order_id,
                },
            )
        else:
            self._handler(
                intent.ref,
                {
                    "status": "Submitted",
                    "filled": 0.0,
                    "remaining": intent.units,
                    "broker_order_id": order_id,
                },
            )
        return order_id

    def _apply_fill(self, spec: SymbolSpec, intent: OrderIntent, price: float) -> None:
        key = (spec.ib_symbol, spec.sec_type)
        old = self._positions.get(key)
        old_units = old.units if old else 0.0
        old_cost = old.avg_cost if old else 0.0
        delta = intent.side.sign * intent.units
        new_units = round(old_units + delta, 8)
        if abs(new_units) < 1e-9:
            self._positions.pop(key, None)
            return
        grows = old_units == 0 or (old_units > 0) == (delta > 0)
        if grows:
            total = abs(old_units) + abs(delta)
            avg = (old_cost * abs(old_units) + price * abs(delta)) / total
        else:
            avg = old_cost if abs(new_units) < abs(old_units) else price
        self._positions[key] = PositionInfo(
            spec.ib_symbol, spec.sec_type, spec.currency, new_units, avg
        )

    async def positions(self) -> list[PositionInfo]:
        return list(self._positions.values())

    def set_position(self, spec: SymbolSpec, units: float, avg_cost: float = 100.0) -> None:
        """Test helper: seed a position."""
        self._positions[(spec.ib_symbol, spec.sec_type)] = PositionInfo(
            spec.ib_symbol, spec.sec_type, spec.currency, units, avg_cost
        )
