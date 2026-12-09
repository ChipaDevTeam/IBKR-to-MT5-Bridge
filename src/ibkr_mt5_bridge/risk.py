"""Pre-trade risk checks. Everything here runs before an order reaches the broker."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from .config import RiskConfig
from .protocol import Action, ErrorCode, ProtocolError
from .symbols import SymbolSpec


class RiskManager:
    def __init__(self, cfg: RiskConfig, clock: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self._clock = clock
        self._stamps: deque[float] = deque()
        self._manual_kill = False
        self._allowed = {s.upper() for s in cfg.allowed_symbols}

    # -- kill switch ------------------------------------------------------------------------
    def set_kill_switch(self, on: bool) -> None:
        self._manual_kill = on

    @property
    def kill_switch_active(self) -> bool:
        if self._manual_kill:
            return True
        path = self.cfg.kill_switch_file
        return bool(path) and Path(path).exists()

    # -- checks -----------------------------------------------------------------------------
    def check_symbol(self, spec: SymbolSpec) -> None:
        if self._allowed and spec.mt5.upper() not in self._allowed:
            raise ProtocolError(ErrorCode.RISK_REJECTED, f"{spec.mt5} is not in allowed_symbols")

    def check_kill_switch(self, action: Action, *, reducing: bool = False) -> None:
        """Block new exposure while the kill switch is on.

        Explicit ``CLOSE``/``CLOSE_ALL`` and plain BUY/SELL orders that strictly *reduce* the
        net position (``reducing=True``) pass, unless ``kill_switch_blocks_closes`` is set.
        """
        if not self.kill_switch_active:
            return
        is_exit = reducing or action in (Action.CLOSE, Action.CLOSE_ALL)
        if is_exit and not self.cfg.kill_switch_blocks_closes:
            return
        raise ProtocolError(ErrorCode.KILL_SWITCH, "kill switch is active: new orders are blocked")

    def check_rate(self) -> None:
        limit = self.cfg.max_orders_per_minute
        if limit <= 0:
            return
        now = self._clock()
        while self._stamps and now - self._stamps[0] > 60.0:
            self._stamps.popleft()
        if len(self._stamps) >= limit:
            raise ProtocolError(
                ErrorCode.RISK_REJECTED, f"rate limit: more than {limit} orders/min"
            )

    def record_order(self) -> None:
        self._stamps.append(self._clock())

    def check_order_size(self, spec: SymbolSpec, units: float) -> None:
        limit = self.cfg.max_order_units
        if limit > 0 and units > limit:
            raise ProtocolError(
                ErrorCode.RISK_REJECTED, f"order size {units:g} exceeds max_order_units {limit:g}"
            )

    def check_position(self, spec: SymbolSpec, current_units: float, delta_units: float) -> None:
        """Reject orders that would push net exposure past the limit (reducing is always fine)."""
        projected = current_units + delta_units
        if abs(projected) <= abs(current_units):
            return
        limit = self.cfg.per_symbol_max_position_units.get(spec.mt5, self.cfg.max_position_units)
        if limit > 0 and abs(projected) > limit:
            raise ProtocolError(
                ErrorCode.RISK_REJECTED,
                f"projected position {projected:g} exceeds limit {limit:g} for {spec.mt5}",
            )
