from __future__ import annotations

import pytest

from ibkr_mt5_bridge.broker import SimBroker
from ibkr_mt5_bridge.config import BridgeConfig, from_dict
from ibkr_mt5_bridge.engine import Engine
from ibkr_mt5_bridge.state import IdempotencyStore

BASE = {
    "risk": {"max_orders_per_minute": 0},
    "symbols": {
        "strip_suffixes": [".m"],
        "map": {
            "AAPL": {"sec_type": "STK"},
            "EURUSD": {"sec_type": "CASH", "ib_symbol": "EUR", "currency": "USD"},
            "ES": {"sec_type": "FUT", "exchange": "CME", "expiry": "202612", "multiplier": "50"},
        },
    },
}


def make_cfg(**overrides: dict) -> BridgeConfig:
    raw = {k: dict(v) if isinstance(v, dict) else v for k, v in BASE.items()}
    for section, values in overrides.items():
        if isinstance(values, dict) and isinstance(raw.get(section), dict):
            raw[section] = {**raw[section], **values}
        else:
            raw[section] = values
    return from_dict(raw, env={})


@pytest.fixture
def cfg() -> BridgeConfig:
    return make_cfg()


@pytest.fixture
async def broker() -> SimBroker:
    b = SimBroker()
    await b.connect()
    return b


@pytest.fixture
def engine_factory(broker: SimBroker):
    def _make(cfg: BridgeConfig) -> Engine:
        return Engine(cfg, broker, IdempotencyStore(":memory:"))

    return _make
