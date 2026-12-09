"""Interactive Brokers implementation of :class:`Broker`, built on ``ib_async``.

NOTE: this module is exercised against a real TWS / IB Gateway only. The unit tests use
``SimBroker``. Always validate on a paper account first (see docs/testing.md).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

from .broker import EventHandler, OrderIntent, PositionInfo
from .config import IBConfig
from .protocol import ErrorCode, OrderType, ProtocolError, TimeInForce
from .symbols import SymbolSpec

log = logging.getLogger(__name__)

_TIF = {TimeInForce.DAY: "DAY", TimeInForce.GTC: "GTC", TimeInForce.IOC: "IOC"}


class IBBroker:
    name = "ibkr"

    def __init__(self, cfg: IBConfig, *, dry_run: bool = False) -> None:
        try:
            import ib_async
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("ib_async is required for mode='ibkr'") from exc
        self._ib_async = ib_async
        self.cfg = cfg
        self.dry_run = dry_run
        self._ib = ib_async.IB()
        self._handler: EventHandler = lambda _r, _e: None
        self._refs: dict[int, str] = {}  # IB orderId -> request ref
        self._reconnect_task: asyncio.Task[None] | None = None
        self._closing = False
        self._ib.disconnectedEvent += self._on_disconnected
        self._ib.errorEvent += self._on_error

    # -- lifecycle --------------------------------------------------------------------------
    @property
    def connected(self) -> bool:
        return bool(self._ib.isConnected())

    def set_event_handler(self, handler: EventHandler) -> None:
        self._handler = handler

    async def connect(self) -> None:
        self._closing = False
        await self._ib.connectAsync(
            self.cfg.host,
            self.cfg.port,
            clientId=self.cfg.client_id,
            timeout=self.cfg.connect_timeout_s,
            readonly=self.cfg.readonly,
            account=self.cfg.account,
        )
        log.info(
            "connected to IBKR %s:%s (clientId=%s)",
            self.cfg.host,
            self.cfg.port,
            self.cfg.client_id,
        )

    async def disconnect(self) -> None:
        self._closing = True
        if self._reconnect_task:
            self._reconnect_task.cancel()
        self._ib.disconnect()

    def _on_disconnected(self) -> None:
        if self._closing:
            return
        log.warning("IBKR connection lost; reconnecting in background")
        if self._reconnect_task is None or self._reconnect_task.done():
            self._reconnect_task = asyncio.get_running_loop().create_task(self._reconnect_loop())

    async def _reconnect_loop(self) -> None:
        delay = self.cfg.reconnect_initial_s
        while not self._closing:
            await asyncio.sleep(delay)
            try:
                await self.connect()
                return
            except Exception as exc:
                log.warning("reconnect failed (%s); retrying in %.0fs", exc, delay)
                delay = min(delay * 2, self.cfg.reconnect_max_s)

    def _on_error(self, req_id: int, code: int, msg: str, _contract: Any = None) -> None:
        # 2104/2106/2158 are informational data-farm notices.
        if code in {2104, 2106, 2107, 2108, 2158}:
            return
        log.warning("IB error reqId=%s code=%s: %s", req_id, code, msg)
        ref = self._refs.get(req_id)
        if ref and code not in {399}:  # 399 is an order warning, not a failure
            self._handler(ref, {"status": "Rejected", "message": f"IB {code}: {msg}"})

    # -- contracts --------------------------------------------------------------------------
    def _contract(self, spec: SymbolSpec) -> Any:
        a = self._ib_async
        if spec.sec_type == "STK":
            return a.Stock(
                spec.ib_symbol,
                spec.exchange,
                spec.currency,
                primaryExchange=spec.primary_exchange or "",
            )
        if spec.sec_type == "CASH":
            # ib_symbol is the BASE currency, currency the QUOTE currency (EUR + USD = EURUSD)
            return a.Forex(symbol=spec.ib_symbol, currency=spec.currency, exchange=spec.exchange)
        if spec.sec_type == "FUT":
            return a.Future(
                spec.ib_symbol,
                spec.expiry or "",
                spec.exchange,
                currency=spec.currency,
                multiplier=spec.multiplier or "",
            )
        if spec.sec_type == "CFD":
            return a.CFD(spec.ib_symbol, exchange=spec.exchange, currency=spec.currency)
        raise ProtocolError(ErrorCode.UNKNOWN_SYMBOL, f"unsupported sec_type {spec.sec_type}")

    async def _qualified(self, spec: SymbolSpec) -> Any:
        contract = self._contract(spec)
        result = await self._ib.qualifyContractsAsync(contract)
        if not result or result[0] is None:
            raise ProtocolError(ErrorCode.UNKNOWN_SYMBOL, f"IBKR could not resolve {spec.mt5}")
        return contract

    # -- orders -----------------------------------------------------------------------------
    def _order(self, intent: OrderIntent, *, transmit: bool = True) -> Any:
        a = self._ib_async
        action, qty = intent.side.value, intent.units
        if intent.order_type is OrderType.LIMIT:
            order = a.LimitOrder(action, qty, intent.limit_price)
        elif intent.order_type is OrderType.STOP:
            order = a.StopOrder(action, qty, intent.stop_price)
        else:
            order = a.MarketOrder(action, qty)
        order.tif = _TIF[intent.tif]
        order.orderRef = intent.ref[:128]
        order.transmit = transmit
        if self.cfg.account:
            order.account = self.cfg.account
        return order

    async def submit(self, spec: SymbolSpec, intent: OrderIntent) -> str:
        if not self.connected:
            raise ProtocolError(ErrorCode.NOT_CONNECTED, "not connected to IBKR")
        if self.dry_run:
            log.info("DRY-RUN: would submit %s %s %s", intent.side, intent.units, spec.ib_symbol)
            self._handler(
                intent.ref,
                {
                    "status": "DryRun",
                    "filled": 0.0,
                    "remaining": intent.units,
                    "broker_order_id": "DRY",
                },
            )
            return "DRY"
        contract = await self._qualified(spec)
        has_bracket = intent.sl is not None or intent.tp is not None
        parent = self._order(intent, transmit=not has_bracket)
        trade = self._ib.placeOrder(contract, parent)
        self._track(trade, intent.ref)
        if has_bracket:
            self._place_children(contract, intent, trade.order.orderId)
        return str(trade.order.orderId)

    def _place_children(self, contract: Any, intent: OrderIntent, parent_id: int) -> None:
        a = self._ib_async
        exit_side = intent.side.opposite.value
        oca = f"oca-{intent.ref}"[:64]
        children = []
        if intent.tp is not None:
            children.append(a.LimitOrder(exit_side, intent.units, intent.tp))
        if intent.sl is not None:
            children.append(a.StopOrder(exit_side, intent.units, intent.sl))
        for i, child in enumerate(children):
            child.parentId = parent_id
            child.ocaGroup = oca
            child.ocaType = 1
            child.tif = "GTC"
            child.orderRef = f"{intent.ref}:{'tp' if child.orderType == 'LMT' else 'sl'}"[:128]
            child.transmit = i == len(children) - 1  # last child transmits the whole bracket
            if self.cfg.account:
                child.account = self.cfg.account
            self._ib.placeOrder(contract, child)

    def _track(self, trade: Any, ref: str) -> None:
        self._refs[trade.order.orderId] = ref

        def on_status(t: Any = trade) -> None:
            s = t.orderStatus
            if s.status == "ValidationError":
                # ib_async uses this status for IB warning 399 (e.g. "order will not be placed
                # until the market opens"). It is informational, not a failure.
                note = t.log[-1].message if t.log else ""
                self._handler(
                    ref,
                    {"status": "Warning", "message": note, "broker_order_id": str(t.order.orderId)},
                )
                return
            self._handler(
                ref,
                {
                    "status": s.status,
                    "filled": float(s.filled or 0),
                    "remaining": float(s.remaining or 0),
                    "avg_price": float(s.avgFillPrice or 0),
                    "broker_order_id": str(t.order.orderId),
                },
            )

        trade.statusEvent += on_status

    async def positions(self) -> list[PositionInfo]:
        if not self.connected:
            raise ProtocolError(ErrorCode.NOT_CONNECTED, "not connected to IBKR")
        out = []
        raw = self._ib.positions(self.cfg.account) if self.cfg.account else self._ib.positions()
        for p in raw:
            units = float(p.position or 0)
            if abs(units) < 1e-9:
                continue
            c = p.contract
            out.append(
                PositionInfo(
                    c.symbol, c.secType, c.currency, units, float(p.avgCost or 0), int(c.conId)
                )
            )
        return out

    async def close(self) -> None:  # convenience for context managers
        with contextlib.suppress(Exception):
            await self.disconnect()
