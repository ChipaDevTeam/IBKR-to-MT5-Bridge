from ibkr_mt5_bridge.protocol import Side

from .conftest import make_cfg


def order(oid="o1", action="BUY", symbol="AAPL", qty=10, **kw):
    return {"type": "order", "id": oid, "action": action, "symbol": symbol, "qty": qty, **kw}


class Sink:
    def __init__(self):
        self.msgs = []

    def __call__(self, m):
        self.msgs.append(m)


async def test_market_buy_acks_and_fills(engine_factory, broker, cfg):
    eng, sink = engine_factory(cfg), Sink()
    resp = await eng.handle(order(), sink)
    assert resp["type"] == "ack" and resp["units"] == 10 and resp["symbol"] == "AAPL"
    assert [m["type"] for m in sink.msgs] == ["ack", "event"]  # ack always precedes events
    assert sink.msgs[1]["status"] == "Filled" and sink.msgs[1]["id"] == "o1"
    (pos,) = await broker.positions()
    assert pos.units == 10


async def test_forex_lot_conversion(engine_factory, broker, cfg):
    eng = engine_factory(cfg)
    resp = await eng.handle(order(symbol="EURUSD", qty=0.1), Sink())
    assert resp["units"] == 10_000 and resp["ib_symbol"] == "EUR"


async def test_duplicate_id_replays_without_second_trade(engine_factory, broker, cfg):
    eng = engine_factory(cfg)
    first = await eng.handle(order(), Sink())
    second = await eng.handle(order(), Sink())
    assert second["duplicate"] is True and second["broker_order_id"] == first["broker_order_id"]
    assert len(broker.submitted) == 1


async def test_rejects_are_also_idempotent(engine_factory, broker, cfg):
    eng = engine_factory(cfg)
    r1 = await eng.handle(order(symbol="NOPE"), Sink())
    r2 = await eng.handle(order(symbol="NOPE"), Sink())
    assert r1["code"] == "UNKNOWN_SYMBOL" and r2["duplicate"] is True


async def test_unknown_symbol_and_bad_message(engine_factory, cfg):
    eng = engine_factory(cfg)
    assert (await eng.handle(order(symbol="NOPE"), Sink()))["code"] == "UNKNOWN_SYMBOL"
    assert (await eng.handle({"type": "order", "id": "x"}, Sink()))["code"] == "BAD_MESSAGE"
    assert (await eng.handle({"type": "wat"}, Sink()))["code"] == "BAD_MESSAGE"


async def test_risk_max_order_rejected_before_broker(engine_factory, broker):
    eng = engine_factory(make_cfg(risk={"max_order_units": 5, "max_orders_per_minute": 0}))
    r = await eng.handle(order(qty=10), Sink())
    assert r["code"] == "RISK_REJECTED" and broker.submitted == []


async def test_position_limit_uses_broker_state(engine_factory, broker):
    eng = engine_factory(make_cfg(risk={"max_position_units": 15, "max_orders_per_minute": 0}))
    assert (await eng.handle(order("a", qty=10), Sink()))["type"] == "ack"
    assert (await eng.handle(order("b", qty=10), Sink()))["code"] == "RISK_REJECTED"
    assert (await eng.handle(order("c", action="SELL", qty=10), Sink()))["type"] == "ack"


async def test_below_min_units_rejected(engine_factory, cfg):
    eng = engine_factory(cfg)
    assert (await eng.handle(order(qty=0.5), Sink()))["code"] == "RISK_REJECTED"


async def test_close_long_and_short(engine_factory, broker, cfg):
    eng = engine_factory(cfg)
    await eng.handle(order("a", qty=10), Sink())
    r = await eng.handle(order("c1", action="CLOSE", qty=None), Sink())
    assert r["units"] == 10 and broker.submitted[-1][1].side is Side.SELL
    assert await broker.positions() == []
    await eng.handle(order("b", action="SELL", qty=4), Sink())
    r = await eng.handle(order("c2", action="CLOSE", qty=None), Sink())
    assert broker.submitted[-1][1].side is Side.BUY and r["units"] == 4


async def test_partial_close_capped_at_position(engine_factory, broker, cfg):
    eng = engine_factory(cfg)
    await eng.handle(order("a", qty=10), Sink())
    r = await eng.handle(order("c", action="CLOSE", qty=3), Sink())
    assert r["units"] == 3
    r = await eng.handle(order("c2", action="CLOSE", qty=99), Sink())
    assert r["units"] == 7


async def test_close_without_position(engine_factory, cfg):
    eng = engine_factory(cfg)
    assert (await eng.handle(order(action="CLOSE", qty=None), Sink()))["code"] == "NO_POSITION"


async def test_close_all(engine_factory, broker, cfg):
    eng = engine_factory(cfg)
    await eng.handle(order("a", qty=10), Sink())
    await eng.handle(order("b", symbol="EURUSD", action="SELL", qty=0.2), Sink())
    r = await eng.handle({"type": "order", "id": "ca", "action": "CLOSE_ALL"}, Sink())
    assert r["type"] == "ack" and len(r["closed"]) == 2
    assert await broker.positions() == []


async def test_kill_switch_blocks_open_not_close(engine_factory, cfg):
    eng = engine_factory(cfg)
    await eng.handle(order("a"), Sink())
    assert (await eng.handle({"type": "kill", "on": True}, Sink()))["active"] is True
    assert (await eng.handle(order("b"), Sink()))["code"] == "KILL_SWITCH"
    assert (await eng.handle(order("c", action="CLOSE", qty=None), Sink()))["type"] == "ack"
    await eng.handle({"type": "kill", "on": False}, Sink())
    assert (await eng.handle(order("d"), Sink()))["type"] == "ack"


async def test_broker_disconnected(engine_factory, broker, cfg):
    eng = engine_factory(cfg)
    await broker.disconnect()
    assert (await eng.handle(order(), Sink()))["code"] == "NOT_CONNECTED"


async def test_broker_failure_is_reported_and_not_swallowed(engine_factory, broker, cfg):
    from ibkr_mt5_bridge.protocol import ErrorCode, ProtocolError

    eng = engine_factory(cfg)
    broker.fail_next = ProtocolError(ErrorCode.BROKER_ERROR, "IB says no")
    r = await eng.handle(order(), Sink())
    assert r["code"] == "BROKER_ERROR" and "IB says no" in r["message"]


async def test_limit_order_reports_submitted_not_filled(engine_factory, cfg):
    eng, sink = engine_factory(cfg), Sink()
    r = await eng.handle(order(order_type="LIMIT", limit_price=99.5, sl=95, tp=110), sink)
    assert r["type"] == "ack"
    assert sink.msgs[1]["status"] == "Submitted"


async def test_positions_report_in_mt5_terms(engine_factory, cfg):
    eng = engine_factory(cfg)
    await eng.handle(order("a", symbol="EURUSD", qty=0.5), Sink())
    r = await eng.handle({"type": "positions"}, Sink())
    (p,) = r["positions"]
    assert p["symbol"] == "EURUSD" and p["lots"] == 0.5 and p["units"] == 50_000


async def test_status_and_ping(engine_factory, cfg):
    eng = engine_factory(cfg)
    s = await eng.handle({"type": "status"}, Sink())
    assert s["broker"] == "sim" and s["broker_connected"] is True and s["kill_switch"] is False
    assert (await eng.handle({"type": "ping", "ts": 7}, Sink()))["ts"] == 7


async def test_concurrent_same_id_places_exactly_one_order(cfg):
    import asyncio

    from ibkr_mt5_bridge.broker import SimBroker
    from ibkr_mt5_bridge.engine import Engine
    from ibkr_mt5_bridge.state import IdempotencyStore

    class SlowBroker(SimBroker):
        async def submit(self, spec, intent):
            await asyncio.sleep(0.05)
            return await super().submit(spec, intent)

    broker = SlowBroker()
    await broker.connect()
    eng = Engine(cfg, broker, IdempotencyStore())
    a, b = Sink(), Sink()
    r1, r2 = await asyncio.gather(eng.handle(order("race"), a), eng.handle(order("race"), b))
    assert len(broker.submitted) == 1
    assert sorted([r1["type"], r2["type"]]) == ["ack", "reject"]
    loser = r1 if r1["type"] == "reject" else r2
    assert loser["code"] == "IN_FLIGHT"
    winner_sink = a if r1["type"] == "ack" else b
    assert [m["type"] for m in winner_sink.msgs] == ["ack", "event"]  # fill not stolen by loser
    again = await eng.handle(order("race"), Sink())
    assert again["duplicate"] is True


async def test_kill_switch_lets_plain_exits_through_but_blocks_growth_and_flips(
    engine_factory, broker, cfg
):
    """The EA mirrors exits as plain BUY/SELL, so those must still work when killed."""
    eng = engine_factory(cfg)
    await eng.handle(order("open", qty=10), Sink())
    await eng.handle({"type": "kill", "on": True}, Sink())
    assert (await eng.handle(order("grow", qty=1), Sink()))["code"] == "KILL_SWITCH"
    assert (await eng.handle(order("flip", action="SELL", qty=15), Sink()))["code"] == "KILL_SWITCH"
    assert (await eng.handle(order("trim", action="SELL", qty=4), Sink()))["type"] == "ack"
    assert (await eng.handle(order("exit", action="SELL", qty=6), Sink()))["type"] == "ack"
    assert await broker.positions() == []
    # flat + killed: any new entry is blocked
    assert (await eng.handle(order("new", qty=1), Sink()))["code"] == "KILL_SWITCH"


async def test_kill_switch_blocks_closes_option_also_blocks_plain_exits(engine_factory):
    eng = engine_factory(
        make_cfg(risk={"kill_switch_blocks_closes": True, "max_orders_per_minute": 0})
    )
    await eng.handle(order("open", qty=10), Sink())
    await eng.handle({"type": "kill", "on": True}, Sink())
    assert (await eng.handle(order("exit", action="SELL", qty=10), Sink()))["code"] == "KILL_SWITCH"


async def test_rejection_reason_after_inactive_still_reaches_client(engine_factory, cfg):
    """IBKR sends Inactive first and the reason later; the reason must not be dropped."""
    eng, sink = engine_factory(cfg), Sink()
    await eng.handle(order("slow", order_type="LIMIT", limit_price=50), sink)
    eng._on_broker_event("slow", {"status": "Inactive"})
    eng._on_broker_event("slow", {"status": "Rejected", "message": "IB 201: no thanks"})
    assert [m.get("status") for m in sink.msgs[1:]] == ["Submitted", "Inactive", "Rejected"]
    assert "no thanks" in sink.msgs[-1]["message"]
    eng._on_broker_event("slow", {"status": "Submitted"})  # after a terminal status: dropped
    assert len(sink.msgs) == 4
