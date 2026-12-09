import pytest

from ibkr_mt5_bridge.symbols import QuantityError, SymbolMap, SymbolSpec, UnknownSymbolError


def test_forex_defaults():
    s = SymbolSpec.from_dict("EURUSD", {"sec_type": "CASH", "ib_symbol": "EUR"})
    assert s.exchange == "IDEALPRO" and s.lot_size == 100_000
    assert s.to_units(0.5) == 50_000


def test_stock_defaults_and_rounding_down():
    s = SymbolSpec.from_dict("AAPL", {})
    assert s.exchange == "SMART" and s.to_units(10) == 10
    assert s.to_units(2.9) == 2  # shares are whole


def test_below_minimum_raises():
    s = SymbolSpec.from_dict("AAPL", {})
    with pytest.raises(QuantityError):
        s.to_units(0.4)


def test_float_noise_does_not_lose_a_step():
    s = SymbolSpec.from_dict("EURUSD", {"sec_type": "CASH", "ib_symbol": "EUR"})
    assert s.to_units(0.07) == 7000  # 0.07 * 100000 == 7000.000000000001


def test_futures_require_expiry():
    with pytest.raises(ValueError, match="expiry"):
        SymbolSpec.from_dict("ES", {"sec_type": "FUT"})


def test_bad_sec_type_and_sizes():
    with pytest.raises(ValueError):
        SymbolSpec.from_dict("X", {"sec_type": "OPT"})
    with pytest.raises(ValueError):
        SymbolSpec.from_dict("X", {"lot_size": 0})


def test_resolve_case_insensitive_and_suffix():
    m = SymbolMap.from_config(
        {"strip_suffixes": [".m"], "map": {"AAPL": {}, "EURUSD": {"sec_type": "CASH"}}}
    )
    assert m.resolve("aapl").ib_symbol == "AAPL"
    assert m.resolve("AAPL.m").ib_symbol == "AAPL"


def test_unknown_symbol_and_default_stock():
    m = SymbolMap.from_config({"map": {}})
    with pytest.raises(UnknownSymbolError):
        m.resolve("TSLA")
    m2 = SymbolMap.from_config({"default_stock": True})
    assert m2.resolve("TSLA").sec_type == "STK"
    with pytest.raises(UnknownSymbolError):
        m2.resolve("DROP TABLE;")


def test_reverse_lookup():
    m = SymbolMap.from_config({"map": {"EURUSD": {"sec_type": "CASH", "ib_symbol": "EUR"}}})
    assert m.to_mt5("EUR", "CASH") == "EURUSD"
    assert m.to_mt5("ZZZ", "STK") == "ZZZ"
    assert m.find_for_position("EUR", "CASH").mt5 == "EURUSD"
