"""Mapping from MT5 symbol names to IBKR contract specifications and unit sizes."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

SEC_TYPES = {"STK", "CASH", "FUT", "CFD"}


class UnknownSymbolError(KeyError):
    pass


class QuantityError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SymbolSpec:
    """How one MT5 symbol maps onto an IBKR contract.

    ``lot_size`` converts MT5 lots to IBKR units (e.g. 100000 for a forex lot, 1 for a share).
    """

    mt5: str
    ib_symbol: str
    sec_type: str = "STK"
    exchange: str = "SMART"
    currency: str = "USD"
    primary_exchange: str | None = None
    expiry: str | None = None  # FUT: YYYYMM or YYYYMMDD
    multiplier: str | None = None  # FUT
    lot_size: float = 1.0
    min_units: float = 1.0
    unit_step: float = 1.0

    def to_units(self, lots: float) -> float:
        """Convert lots to broker units, rounded down to ``unit_step``."""
        raw = lots * self.lot_size
        steps = math.floor(raw / self.unit_step + 1e-9)
        units = steps * self.unit_step
        if units < self.min_units - 1e-9:
            raise QuantityError(
                f"{lots} lots = {raw:g} units, below minimum {self.min_units:g} for {self.mt5}"
            )
        return round(units, 8)

    def to_lots(self, units: float) -> float:
        return units / self.lot_size

    @classmethod
    def from_dict(cls, mt5: str, d: dict[str, Any]) -> SymbolSpec:
        sec_type = str(d.get("sec_type", "STK")).upper()
        if sec_type not in SEC_TYPES:
            raise ValueError(f"symbol '{mt5}': sec_type must be one of {sorted(SEC_TYPES)}")
        if sec_type == "FUT" and not d.get("expiry"):
            raise ValueError(f"symbol '{mt5}': FUT needs 'expiry' (YYYYMM)")
        defaults = {"CASH": (100_000.0, 1.0, 1.0)}.get(sec_type, (1.0, 1.0, 1.0))
        lot_size = float(d.get("lot_size", defaults[0]))
        spec = cls(
            mt5=mt5,
            ib_symbol=str(d.get("ib_symbol", mt5)),
            sec_type=sec_type,
            exchange=str(d.get("exchange", "IDEALPRO" if sec_type == "CASH" else "SMART")),
            currency=str(d.get("currency", "USD")),
            primary_exchange=d.get("primary_exchange"),
            expiry=str(d["expiry"]) if d.get("expiry") else None,
            multiplier=str(d["multiplier"]) if d.get("multiplier") else None,
            lot_size=lot_size,
            min_units=float(d.get("min_units", defaults[1])),
            unit_step=float(d.get("unit_step", defaults[2])),
        )
        if spec.lot_size <= 0 or spec.unit_step <= 0 or spec.min_units <= 0:
            raise ValueError(f"symbol '{mt5}': lot_size/min_units/unit_step must be > 0")
        return spec


class SymbolMap:
    """Resolve MT5 symbols (case-insensitive, optional broker suffixes) to specs."""

    def __init__(
        self,
        specs: dict[str, SymbolSpec] | None = None,
        *,
        suffixes: tuple[str, ...] = (),
        default_stock: bool = False,
        default_currency: str = "USD",
    ) -> None:
        self._specs = {k.upper(): v for k, v in (specs or {}).items()}
        self._suffixes = tuple(s.upper() for s in suffixes)
        self._default_stock = default_stock
        self._default_currency = default_currency

    @classmethod
    def from_config(cls, section: dict[str, Any]) -> SymbolMap:
        raw = section.get("map", {})
        specs = {name: SymbolSpec.from_dict(name, d) for name, d in raw.items()}
        return cls(
            specs,
            suffixes=tuple(section.get("strip_suffixes", ())),
            default_stock=bool(section.get("default_stock", False)),
            default_currency=str(section.get("default_currency", "USD")),
        )

    def _normalise(self, symbol: str) -> str:
        s = symbol.strip().upper()
        for suffix in self._suffixes:
            if s.endswith(suffix) and len(s) > len(suffix):
                return s[: -len(suffix)]
        return s

    def resolve(self, symbol: str) -> SymbolSpec:
        key = self._normalise(symbol)
        spec = self._specs.get(key) or self._specs.get(symbol.strip().upper())
        if spec is not None:
            return spec
        if self._default_stock and key.replace(".", "").replace("-", "").isalnum():
            return SymbolSpec(mt5=key, ib_symbol=key, currency=self._default_currency)
        raise UnknownSymbolError(
            f"symbol '{symbol}' is not in [symbols.map] (and default_stock is off)"
        )

    def to_mt5(self, ib_symbol: str, sec_type: str) -> str:
        """Reverse lookup for reporting positions back to MT5."""
        for spec in self._specs.values():
            if spec.ib_symbol.upper() == ib_symbol.upper() and spec.sec_type == sec_type:
                return spec.mt5
        return ib_symbol

    def find_for_position(self, ib_symbol: str, sec_type: str) -> SymbolSpec | None:
        for spec in self._specs.values():
            if spec.ib_symbol.upper() == ib_symbol.upper() and spec.sec_type == sec_type:
                return spec
        return None

    def all(self) -> list[SymbolSpec]:
        return list(self._specs.values())
