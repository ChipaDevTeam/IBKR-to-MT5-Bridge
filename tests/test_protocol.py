import json

import pytest

from ibkr_mt5_bridge.protocol import (
    Action,
    ErrorCode,
    OrderType,
    ProtocolError,
    decode_line,
    encode,
    parse_order,
)


def order(**kw):
    base = {"type": "order", "id": "a1", "action": "BUY", "symbol": "AAPL", "qty": 1}
    base.update(kw)
    return base


def test_decode_valid_and_encode_roundtrip():
    msg = {"type": "ping", "ts": 1}
    assert decode_line(encode(msg)) == msg


@pytest.mark.parametrize("raw", [b"", b"   \n", b"not json", b"[1,2]", b"\xff\xfe"])
def test_decode_rejects_garbage(raw):
    with pytest.raises(ProtocolError) as e:
        decode_line(raw)
    assert e.value.code in {ErrorCode.BAD_JSON, ErrorCode.BAD_MESSAGE}


def test_decode_too_large():
    with pytest.raises(ProtocolError):
        decode_line(b"x" * (70 * 1024))


def test_decode_strips_trailing_nul():  # MQL5 string conversions can leave a NUL
    assert decode_line(b'{"a":1}\x00\n') == {"a": 1}


def test_parse_minimal_market_order():
    r = parse_order(order())
    assert r.action is Action.BUY and r.qty == 1.0 and r.order_type is OrderType.MARKET


def test_action_and_enums_case_insensitive():
    assert parse_order(order(action="sell", order_type="market")).action is Action.SELL


@pytest.mark.parametrize(
    "patch",
    [
        {"id": ""},
        {"id": 5},
        {"id": "x" * 200},
        {"action": "HODL"},
        {"symbol": ""},
        {"qty": 0},
        {"qty": -1},
        {"qty": "1"},
        {"qty": True},
        {"qty": float("nan")},
        {"order_type": "LIMIT"},  # missing limit_price
        {"order_type": "STOP"},  # missing stop_price
        {"tif": "FOREVER"},
        {"sl": -1},
        {"tp": "high"},
    ],
)
def test_parse_rejects_bad_orders(patch):
    with pytest.raises(ProtocolError) as e:
        parse_order(order(**patch))
    assert e.value.code is ErrorCode.BAD_MESSAGE


def test_buy_without_qty_rejected_but_close_without_qty_ok():
    d = order()
    del d["qty"]
    with pytest.raises(ProtocolError):
        parse_order(d)
    assert parse_order(order(action="CLOSE", qty=None)).qty is None


def test_close_all_needs_no_symbol():
    d = {"type": "order", "id": "c", "action": "CLOSE_ALL"}
    assert parse_order(d).symbol == ""


def test_zero_sl_tp_means_unset():
    r = parse_order(order(sl=0, tp=0))
    assert r.sl is None and r.tp is None


def test_bracket_sides_validated():
    parse_order(order(order_type="LIMIT", limit_price=100, sl=95, tp=110))
    with pytest.raises(ProtocolError):
        parse_order(order(order_type="LIMIT", limit_price=100, sl=105, tp=110))  # SL above buy
    with pytest.raises(ProtocolError):
        parse_order(order(sl=120, tp=110))  # sl >= tp on a buy
    parse_order(order(action="SELL", order_type="LIMIT", limit_price=100, sl=105, tp=90))
    with pytest.raises(ProtocolError):
        parse_order(order(action="SELL", order_type="LIMIT", limit_price=100, sl=95, tp=90))


def test_comment_truncated():
    assert len(parse_order(order(comment="x" * 500)).comment) == 64


def test_encode_is_one_line():
    out = encode({"type": "x", "s": "a\nb"})
    assert out.endswith(b"\n") and out.count(b"\n") == 1
    assert json.loads(out)["s"] == "a\nb"
