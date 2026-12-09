import pytest

from ibkr_mt5_bridge.config import RiskConfig
from ibkr_mt5_bridge.protocol import Action, ErrorCode, ProtocolError
from ibkr_mt5_bridge.risk import RiskManager
from ibkr_mt5_bridge.symbols import SymbolSpec

AAPL = SymbolSpec(mt5="AAPL", ib_symbol="AAPL")


def code(fn, *a):
    with pytest.raises(ProtocolError) as e:
        fn(*a)
    return e.value.code


def test_rate_limit_sliding_window():
    now = [0.0]
    r = RiskManager(RiskConfig(max_orders_per_minute=2), clock=lambda: now[0])
    for _ in range(2):
        r.check_rate()
        r.record_order()
    assert code(r.check_rate) is ErrorCode.RISK_REJECTED
    now[0] = 61.0
    r.check_rate()  # window slid


def test_rate_limit_disabled():
    r = RiskManager(RiskConfig(max_orders_per_minute=0))
    for _ in range(1000):
        r.record_order()
    r.check_rate()


def test_max_order_units():
    r = RiskManager(RiskConfig(max_order_units=10))
    r.check_order_size(AAPL, 10)
    assert code(r.check_order_size, AAPL, 11) is ErrorCode.RISK_REJECTED


def test_position_limit_blocks_growth_but_allows_reduction():
    r = RiskManager(RiskConfig(max_position_units=100))
    r.check_position(AAPL, 90, 10)
    assert code(r.check_position, AAPL, 90, 11) is ErrorCode.RISK_REJECTED
    assert code(r.check_position, AAPL, -90, -11) is ErrorCode.RISK_REJECTED
    r.check_position(AAPL, 150, -10)  # already over limit, but this reduces exposure
    r.check_position(AAPL, 100, -150)  # flips to -50: smaller |position|, allowed


def test_per_symbol_limit_overrides_global():
    r = RiskManager(RiskConfig(max_position_units=1000, per_symbol_max_position_units={"AAPL": 5}))
    assert code(r.check_position, AAPL, 0, 6) is ErrorCode.RISK_REJECTED


def test_allowed_symbols():
    r = RiskManager(RiskConfig(allowed_symbols=["msft"]))
    assert code(r.check_symbol, AAPL) is ErrorCode.RISK_REJECTED
    r.check_symbol(SymbolSpec(mt5="MSFT", ib_symbol="MSFT"))


def test_kill_switch_manual_and_file(tmp_path):
    f = tmp_path / "STOP"
    r = RiskManager(RiskConfig(kill_switch_file=str(f)))
    r.check_kill_switch(Action.BUY)
    f.touch()
    assert code(r.check_kill_switch, Action.BUY) is ErrorCode.KILL_SWITCH
    r.check_kill_switch(Action.CLOSE)  # closes allowed by default
    r.check_kill_switch(Action.CLOSE_ALL)
    f.unlink()
    r.check_kill_switch(Action.SELL)
    r.set_kill_switch(True)
    assert code(r.check_kill_switch, Action.SELL) is ErrorCode.KILL_SWITCH


def test_kill_switch_allows_reducing_orders_but_not_growth():
    r = RiskManager(RiskConfig())
    r.set_kill_switch(True)
    r.check_kill_switch(Action.SELL, reducing=True)
    assert code(r.check_kill_switch, Action.SELL) is ErrorCode.KILL_SWITCH


def test_kill_switch_can_block_closes():
    r = RiskManager(RiskConfig(kill_switch_blocks_closes=True))
    r.set_kill_switch(True)
    assert code(r.check_kill_switch, Action.CLOSE) is ErrorCode.KILL_SWITCH
    assert code(r.check_kill_switch, Action.SELL) is not None
    with pytest.raises(ProtocolError):
        r.check_kill_switch(Action.SELL, reducing=True)
