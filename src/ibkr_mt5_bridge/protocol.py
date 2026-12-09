"""Wire protocol: newline-delimited JSON between the MT5 EA and the bridge.

See ``docs/protocol.md`` for the full specification.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, TypeVar

MAX_LINE_BYTES = 64 * 1024


class ErrorCode(StrEnum):
    BAD_JSON = "BAD_JSON"
    BAD_MESSAGE = "BAD_MESSAGE"
    UNAUTHORIZED = "UNAUTHORIZED"
    UNKNOWN_SYMBOL = "UNKNOWN_SYMBOL"
    RISK_REJECTED = "RISK_REJECTED"
    KILL_SWITCH = "KILL_SWITCH"
    BROKER_ERROR = "BROKER_ERROR"
    NOT_CONNECTED = "NOT_CONNECTED"
    NO_POSITION = "NO_POSITION"
    IN_FLIGHT = "IN_FLIGHT"
    INTERNAL = "INTERNAL"


class ProtocolError(Exception):
    """A request that cannot be accepted. Carries a machine-readable code."""

    def __init__(self, code: ErrorCode, message: str, msg_id: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.msg_id = msg_id


class Action(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    CLOSE = "CLOSE"
    CLOSE_ALL = "CLOSE_ALL"


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"

    @property
    def sign(self) -> int:
        return 1 if self is Side.BUY else -1

    @property
    def opposite(self) -> Side:
        return Side.SELL if self is Side.BUY else Side.BUY


class OrderType(StrEnum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


class TimeInForce(StrEnum):
    DAY = "DAY"
    GTC = "GTC"
    IOC = "IOC"


@dataclass(frozen=True, slots=True)
class OrderRequest:
    """A validated order request from MT5. ``qty`` is in MT5 lots."""

    id: str
    action: Action
    symbol: str
    qty: float | None
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = None
    stop_price: float | None = None
    sl: float | None = None
    tp: float | None = None
    tif: TimeInForce = TimeInForce.DAY
    comment: str = ""


def decode_line(line: bytes | str) -> dict[str, Any]:
    """Decode one JSON line into a dict, raising :class:`ProtocolError` on failure."""
    if isinstance(line, bytes):
        if len(line) > MAX_LINE_BYTES:
            raise ProtocolError(ErrorCode.BAD_MESSAGE, "message too large")
        try:
            line = line.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProtocolError(ErrorCode.BAD_JSON, "invalid UTF-8") from exc
    line = line.strip().strip("\x00")
    if not line:
        raise ProtocolError(ErrorCode.BAD_JSON, "empty message")
    try:
        obj = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ProtocolError(ErrorCode.BAD_JSON, f"invalid JSON: {exc.msg}") from exc
    if not isinstance(obj, dict):
        raise ProtocolError(ErrorCode.BAD_MESSAGE, "message must be a JSON object")
    return obj


def encode(msg: dict[str, Any]) -> bytes:
    """Encode a message as one compact JSON line (with trailing newline)."""
    return json.dumps(msg, separators=(",", ":"), default=str).encode("utf-8") + b"\n"


def _opt_price(d: dict[str, Any], key: str, msg_id: str) -> float | None:
    value = d.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ProtocolError(ErrorCode.BAD_MESSAGE, f"'{key}' must be a number", msg_id)
    if not math.isfinite(value):
        raise ProtocolError(ErrorCode.BAD_MESSAGE, f"'{key}' must be finite", msg_id)
    if value == 0:  # MT5 uses 0 for "not set"
        return None
    if value < 0:
        raise ProtocolError(ErrorCode.BAD_MESSAGE, f"'{key}' must be positive", msg_id)
    return float(value)


_E = TypeVar("_E", bound=StrEnum)


def _enum(cls: type[_E], value: Any, field: str, msg_id: str) -> _E:
    try:
        return cls(str(value).upper())
    except ValueError:
        allowed = ", ".join(m.value for m in cls)
        raise ProtocolError(
            ErrorCode.BAD_MESSAGE, f"'{field}' must be one of: {allowed}", msg_id
        ) from None


def parse_order(d: dict[str, Any]) -> OrderRequest:
    """Validate an ``order`` message and return an :class:`OrderRequest`."""
    msg_id = d.get("id")
    if not isinstance(msg_id, str) or not msg_id or len(msg_id) > 128:
        raise ProtocolError(ErrorCode.BAD_MESSAGE, "'id' must be a non-empty string (<=128)")

    action = _enum(Action, d.get("action"), "action", msg_id)

    symbol = d.get("symbol", "")
    if action is not Action.CLOSE_ALL and (not isinstance(symbol, str) or not symbol):
        raise ProtocolError(ErrorCode.BAD_MESSAGE, "'symbol' is required", msg_id)
    if not isinstance(symbol, str):
        symbol = ""

    qty_raw = d.get("qty")
    qty: float | None = None
    if qty_raw is not None:
        if isinstance(qty_raw, bool) or not isinstance(qty_raw, int | float):
            raise ProtocolError(ErrorCode.BAD_MESSAGE, "'qty' must be a number", msg_id)
        if not math.isfinite(qty_raw) or qty_raw <= 0:
            raise ProtocolError(ErrorCode.BAD_MESSAGE, "'qty' must be > 0", msg_id)
        qty = float(qty_raw)
    if action in (Action.BUY, Action.SELL) and qty is None:
        raise ProtocolError(ErrorCode.BAD_MESSAGE, "'qty' is required for BUY/SELL", msg_id)

    order_type = _enum(OrderType, d.get("order_type", "MARKET"), "order_type", msg_id)
    tif = _enum(TimeInForce, d.get("tif", "DAY"), "tif", msg_id)
    limit_price = _opt_price(d, "limit_price", msg_id)
    stop_price = _opt_price(d, "stop_price", msg_id)
    sl = _opt_price(d, "sl", msg_id)
    tp = _opt_price(d, "tp", msg_id)

    if action in (Action.BUY, Action.SELL):
        if order_type is OrderType.LIMIT and limit_price is None:
            raise ProtocolError(ErrorCode.BAD_MESSAGE, "LIMIT order needs 'limit_price'", msg_id)
        if order_type is OrderType.STOP and stop_price is None:
            raise ProtocolError(ErrorCode.BAD_MESSAGE, "STOP order needs 'stop_price'", msg_id)
        _validate_bracket(action, order_type, limit_price, stop_price, sl, tp, msg_id)

    comment = d.get("comment", "")
    if not isinstance(comment, str):
        comment = str(comment)

    return OrderRequest(
        id=msg_id,
        action=action,
        symbol=symbol,
        qty=qty,
        order_type=order_type,
        limit_price=limit_price,
        stop_price=stop_price,
        sl=sl,
        tp=tp,
        tif=tif,
        comment=comment[:64],
    )


def _validate_bracket(
    action: Action,
    order_type: OrderType,
    limit_price: float | None,
    stop_price: float | None,
    sl: float | None,
    tp: float | None,
    msg_id: str,
) -> None:
    """Check SL/TP sit on the correct side of each other and of the entry (when known)."""
    is_buy = action is Action.BUY
    if sl is not None and tp is not None and ((is_buy and sl >= tp) or (not is_buy and sl <= tp)):
        raise ProtocolError(ErrorCode.BAD_MESSAGE, "'sl' and 'tp' are on the wrong sides", msg_id)
    entry = limit_price if order_type is OrderType.LIMIT else stop_price
    if entry is None:
        return
    if sl is not None and ((is_buy and sl >= entry) or (not is_buy and sl <= entry)):
        raise ProtocolError(ErrorCode.BAD_MESSAGE, "'sl' is on the wrong side of entry", msg_id)
    if tp is not None and ((is_buy and tp <= entry) or (not is_buy and tp >= entry)):
        raise ProtocolError(ErrorCode.BAD_MESSAGE, "'tp' is on the wrong side of entry", msg_id)


def reject(code: ErrorCode, message: str, msg_id: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "reject", "code": code.value, "message": message}
    if msg_id is not None:
        out["id"] = msg_id
    return out
