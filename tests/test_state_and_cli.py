import asyncio
import json
from pathlib import Path

from ibkr_mt5_bridge import cli
from ibkr_mt5_bridge.state import IdempotencyStore

ROOT = Path(__file__).resolve().parent.parent


def test_store_persists_across_instances(tmp_path):
    db = str(tmp_path / "s.db")
    a = IdempotencyStore(db)
    a.put("x", {"type": "ack", "n": 1})
    a.close()
    b = IdempotencyStore(db)
    assert b.get("x") == {"type": "ack", "n": 1}
    assert b.get("missing") is None and b.count() == 1
    b.close()


def test_store_prune_keeps_latest():
    s = IdempotencyStore()
    for i in range(10):
        s.put(str(i), {"i": i})
    s.prune(keep_last=3)
    assert s.count() == 3 and s.get("9") and not s.get("0")


def test_cli_check_config_and_symbols(capsys):
    cfg = str(ROOT / "config.example.toml")
    assert cli.main(["check-config", "-c", cfg]) == 0
    assert "OK" in capsys.readouterr().out
    assert cli.main(["symbols", "-c", cfg, "EURUSD"]) == 0
    assert "100000" in capsys.readouterr().out
    assert cli.main(["symbols", "-c", cfg, "NOPE"]) == 2


def test_cli_bad_config(tmp_path, capsys):
    p = tmp_path / "c.toml"
    p.write_text('mode = "nonsense"')
    assert cli.main(["check-config", "-c", str(p)]) == 2
    assert "config error" in capsys.readouterr().err


async def test_cli_send_against_live_server():
    from ibkr_mt5_bridge.broker import SimBroker
    from ibkr_mt5_bridge.engine import Engine
    from ibkr_mt5_bridge.server import BridgeServer

    from .conftest import make_cfg

    cfg = make_cfg()
    cfg.server.port = 0
    broker = SimBroker()
    await broker.connect()
    server = BridgeServer(cfg.server, Engine(cfg, broker, IdempotencyStore()))
    await server.start()
    try:
        out = await cli.send_once("127.0.0.1", server.port, "", {"type": "status"}, 0.5)
        assert [m["type"] for m in out] == ["hello_ack", "status"]
        assert json.dumps(out[1])  # serialisable
    finally:
        await server.stop()
    await asyncio.sleep(0)
