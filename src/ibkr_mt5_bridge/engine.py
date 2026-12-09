"""The engine: validates a request, applies risk checks, executes it, reports the result."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from . import PROTOCOL_VERSION, __version__
from .broker import Broker, OrderIntent, PositionInfo
from .config import BridgeConfig
from .protocol import (
    Action,
    ErrorCode,
    OrderRequest,
    ProtocolError,
    Side,
    parse_order,
    reject,
)
from .risk import RiskManager
from .state import IdempotencyStore
from .symbols import QuantityError, SymbolMap, SymbolSpec, UnknownSymbolError

log = logging.getLogger(__name__)

Emitter = Callable[[dict[str, Any]], None]
_MAX_PENDING = 10_000


class Engine:
    def __init__(
        self,
        cfg: BridgeConfig,
        broker: Broker,
        store: IdempotencyStore,
        risk: RiskManager | None = None,
    ) -> None:
        self.cfg = cfg
        self.broker = broker
        self.store = store
        self.risk = risk or RiskManager(cfg.risk)
        self.symbols: SymbolMap = cfg.symbols
        self._pending: dict[str, Emitter] = {}
        # Events that arrive while an order is still being submitted are held here so the
        # client always sees ``ack`` before any ``event`` for the same id.
        self._held: dict[str, list[dict[str, Any]]] = {}
        self.broker.set_event_handler(self._on_broker_event)

    # -- broker -> client events ------------------------------------------------------------
    def _on_broker_event(self, ref: str, event: dict[str, Any]) -> None:
        base_id = ref.split(":", 1)[0]
        emit = self._pending.get(base_id)
        msg = {"type": "event", "id": ref, **event}
        log.info("event %s", msg)
        if base_id in self._held:
            self._held[base_id].append(msg)
        elif emit is not None:
            emit(msg)
        # "Inactive" is deliberately NOT terminal: IBKR sends it first and the reason arrives
        # as a separate error afterwards (reported as "Rejected").
        if event.get("status") in {"Filled", "Cancelled", "ApiCancelled", "Rejected"}:
            self._pending.pop(base_id, None)

    # -- message dispatch -------------------------------------------------------------------
    async def handle(self, msg: dict[str, Any], emit: Emitter) -> dict[str, Any]:
        """Handle one message: emit its response, then any held events; also return the response."""
        response = await self._dispatch(msg, emit)
        emit(response)
        if response.get("code") != ErrorCode.IN_FLIGHT:  # not ours to flush
            for event in self._held.pop(str(response.get("id")), []):
                emit(event)
        return response

    async def _dispatch(self, msg: dict[str, Any], emit: Emitter) -> dict[str, Any]:
        mtype = msg.get("type")
        try:
            if mtype == "order":
                return await self._handle_order(msg, emit)
            if mtype == "positions":
                return await self._handle_positions()
            if mtype == "ping":
                return {"type": "pong", "ts": msg.get("ts")}
            if mtype == "status":
                return self.status()
            if mtype == "kill":
                self.risk.set_kill_switch(bool(msg.get("on", True)))
                return {"type": "kill_ack", "active": self.risk.kill_switch_active}
            raise ProtocolError(ErrorCode.BAD_MESSAGE, f"unknown message type: {mtype!r}")
        except ProtocolError as exc:
            return reject(exc.code, exc.message, exc.msg_id or msg.get("id"))
        except Exception:
            log.exception("internal error handling %r", mtype)
            return reject(ErrorCode.INTERNAL, "internal error (see bridge log)", msg.get("id"))

    def status(self) -> dict[str, Any]:
        return {
            "type": "status",
            "version": __version__,
            "protocol": PROTOCOL_VERSION,
            "mode": self.cfg.mode,
            "dry_run": self.cfg.dry_run,
            "broker": self.broker.name,
            "broker_connected": self.broker.connected,
            "kill_switch": self.risk.kill_switch_active,
            "orders_seen": self.store.count(),
        }

    async def _handle_positions(self) -> dict[str, Any]:
        positions = await self.broker.positions()
        return {"type": "positions", "positions": [self._position_json(p) for p in positions]}

    def _position_json(self, p: PositionInfo) -> dict[str, Any]:
        spec = self.symbols.find_for_position(p.ib_symbol, p.sec_type)
        lots = spec.to_lots(p.units) if spec else p.units
        return {
            "symbol": spec.mt5 if spec else p.ib_symbol,
            "ib_symbol": p.ib_symbol,
            "sec_type": p.sec_type,
            "units": p.units,
            "lots": round(lots, 8),
            "avg_cost": p.avg_cost,
        }

    # -- orders -----------------------------------------------------------------------------
    async def _handle_order(self, msg: dict[str, Any], emit: Emitter) -> dict[str, Any]:
        req = parse_order(msg)
        cached = self.store.get(req.id)
        if cached is not None:
            log.info("duplicate order id=%s; replaying previous response", req.id)
            return {**cached, "duplicate": True}
        if req.id in self._held:  # same id already being processed (e.g. two connections)
            return reject(
                ErrorCode.IN_FLIGHT, "an order with this id is still being processed", req.id
            )

        # Register the emitter first: simulated/fast brokers can fill before submit() returns.
        if len(self._pending) >= _MAX_PENDING:  # bound memory: drop the oldest listener
            self._pending.pop(next(iter(self._pending)))
        self._pending[req.id] = emit
        self._held[req.id] = []
        try:
            response = await self._execute(req)
        except ProtocolError as exc:
            response = reject(exc.code, exc.message, req.id)
        except Exception:
            log.exception("order %s failed", req.id)
            response = reject(ErrorCode.INTERNAL, "internal error (see bridge log)", req.id)
        if response["type"] == "reject":
            self._pending.pop(req.id, None)
        self.store.put(req.id, response)
        log.info("order id=%s -> %s", req.id, response)
        return response

    async def _execute(self, req: OrderRequest) -> dict[str, Any]:
        if req.action in (Action.CLOSE, Action.CLOSE_ALL):
            self.risk.check_kill_switch(req.action)
        if not self.broker.connected:
            raise ProtocolError(ErrorCode.NOT_CONNECTED, "broker is not connected")

        if req.action is Action.CLOSE_ALL:
            return await self._close_all(req)

        try:
            spec = self.symbols.resolve(req.symbol)
        except UnknownSymbolError as exc:
            raise ProtocolError(ErrorCode.UNKNOWN_SYMBOL, str(exc.args[0])) from None
        self.risk.check_symbol(spec)

        if req.action is Action.CLOSE:
            return await self._close(req, spec)
        return await self._open(req, spec)

    def _units(self, spec: SymbolSpec, lots: float) -> float:
        try:
            return spec.to_units(lots)
        except QuantityError as exc:
            raise ProtocolError(ErrorCode.RISK_REJECTED, str(exc)) from None

    async def _net_units(self, spec: SymbolSpec) -> float:
        for p in await self.broker.positions():
            if p.ib_symbol.upper() == spec.ib_symbol.upper() and p.sec_type == spec.sec_type:
                return p.units
        return 0.0

    async def _open(self, req: OrderRequest, spec: SymbolSpec) -> dict[str, Any]:
        assert req.qty is not None
        units = self._units(spec, req.qty)
        side = Side(req.action.value)
        current = await self._net_units(spec)
        delta = side.sign * units
        projected = current + delta
        # An exit that shrinks the position without flipping it stays allowed under the kill switch.
        reducing = abs(projected) < abs(current) and current * projected >= 0
        self.risk.check_kill_switch(req.action, reducing=reducing)
        self.risk.check_order_size(spec, units)
        self.risk.check_rate()
        self.risk.check_position(spec, current, delta)

        intent = OrderIntent(
            ref=req.id,
            side=side,
            units=units,
            order_type=req.order_type,
            limit_price=req.limit_price,
            stop_price=req.stop_price,
            tif=req.tif,
            sl=req.sl,
            tp=req.tp,
            comment=req.comment,
        )
        self.risk.record_order()
        broker_id = await self.broker.submit(spec, intent)
        return self._ack(req, spec, units, broker_id)

    async def _close(self, req: OrderRequest, spec: SymbolSpec) -> dict[str, Any]:
        current = await self._net_units(spec)
        if abs(current) < 1e-9:
            raise ProtocolError(ErrorCode.NO_POSITION, f"no open position in {spec.mt5}")
        units = abs(current)
        if req.qty is not None:
            units = min(units, self._units(spec, req.qty))
        self.risk.check_rate()
        side = Side.SELL if current > 0 else Side.BUY
        intent = OrderIntent(ref=req.id, side=side, units=units, comment=req.comment)
        self.risk.record_order()
        broker_id = await self.broker.submit(spec, intent)
        return self._ack(req, spec, units, broker_id)

    async def _close_all(self, req: OrderRequest) -> dict[str, Any]:
        positions = await self.broker.positions()
        if not positions:
            raise ProtocolError(ErrorCode.NO_POSITION, "no open positions")
        closed = []
        for i, p in enumerate(positions):
            spec = self.symbols.find_for_position(p.ib_symbol, p.sec_type) or SymbolSpec(
                mt5=p.ib_symbol, ib_symbol=p.ib_symbol, sec_type=p.sec_type, currency=p.currency
            )
            side = Side.SELL if p.units > 0 else Side.BUY
            intent = OrderIntent(ref=f"{req.id}:{i}", side=side, units=abs(p.units))
            self.risk.record_order()
            await self.broker.submit(spec, intent)
            closed.append({"symbol": spec.mt5, "units": abs(p.units), "side": side.value})
        return {"type": "ack", "id": req.id, "status": "accepted", "closed": closed}

    @staticmethod
    def _ack(req: OrderRequest, spec: SymbolSpec, units: float, broker_id: str) -> dict[str, Any]:
        return {
            "type": "ack",
            "id": req.id,
            "status": "accepted",
            "symbol": spec.mt5,
            "ib_symbol": spec.ib_symbol,
            "units": units,
            "broker_order_id": broker_id,
        }
