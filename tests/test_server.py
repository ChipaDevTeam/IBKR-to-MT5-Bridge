"""End-to-end tests over a real TCP socket using the simulated broker."""

import asyncio
import contextlib
import json

import pytest

from ibkr_mt5_bridge.broker import SimBroker
from ibkr_mt5_bridge.engine import Engine
from ibkr_mt5_bridge.server import BridgeServer
from ibkr_mt5_bridge.state import IdempotencyStore

from .conftest import make_cfg


class Client:
    def __init__(self, reader, writer):
        self.r, self.w = reader, writer

    async def send(self, obj):
        self.w.write(json.dumps(obj).encode() + b"\n")
        await self.w.drain()

    async def raw(self, data: bytes):
        self.w.write(data)
        await self.w.drain()

    async def recv(self):
        line = await asyncio.wait_for(self.r.readline(), 3)
        return json.loads(line) if line else None

    async def close(self):
        self.w.close()
        await self.w.wait_closed()


@pytest.fixture
async def running():
    started = []

    async def _start(**server_cfg):
        cfg = make_cfg(server={"port": 1, **server_cfg})  # port replaced below
        broker = SimBroker()
        await broker.connect()
        engine = Engine(cfg, broker, IdempotencyStore(":memory:"))
        cfg.server.port = 0  # ephemeral
        server = BridgeServer(cfg.server, engine)
        await server.start()
        started.append(server)
        return server, broker

    yield _start
    for s in started:
        await s.stop()


async def connect(server) -> Client:
    r, w = await asyncio.open_connection("127.0.0.1", server.port)
    return Client(r, w)


async def test_hello_order_fill_roundtrip(running):
    server, broker = await running()
    c = await connect(server)
    await c.send({"type": "hello", "client": "t"})
    assert (await c.recv())["type"] == "hello_ack"
    await c.send({"type": "order", "id": "1", "action": "BUY", "symbol": "AAPL", "qty": 5})
    ack, fill = await c.recv(), await c.recv()  # ack first, then the fill event
    assert ack["type"] == "ack" and fill["type"] == "event" and fill["status"] == "Filled"
    assert len(broker.submitted) == 1
    await c.close()


async def test_works_without_hello_when_no_token(running):
    server, _ = await running()
    c = await connect(server)
    await c.send({"type": "ping", "ts": 1})
    assert (await c.recv())["type"] == "pong"
    await c.close()


async def test_auth_required_and_enforced(running):
    server, broker = await running(auth_token="s" * 16)
    c = await connect(server)
    await c.send({"type": "order", "id": "1", "action": "BUY", "symbol": "AAPL", "qty": 1})
    assert (await c.recv())["code"] == "UNAUTHORIZED"
    assert await c.recv() is None  # connection closed
    assert broker.submitted == []

    c = await connect(server)
    await c.send({"type": "hello", "token": "wrong"})
    assert (await c.recv())["code"] == "UNAUTHORIZED"

    c = await connect(server)
    await c.send({"type": "hello", "token": "s" * 16})
    assert (await c.recv())["type"] == "hello_ack"


async def test_garbage_does_not_kill_connection(running):
    server, _ = await running()
    c = await connect(server)
    await c.raw(b"this is not json\n")
    assert (await c.recv())["code"] == "BAD_JSON"
    await c.send({"type": "ping"})
    assert (await c.recv())["type"] == "pong"
    await c.close()


async def test_oversized_line_closes_connection(running):
    server, _ = await running()
    c = await connect(server)
    # The server may reset the socket while we are still writing; that is also "closed".
    try:
        await c.raw(b"x" * (200 * 1024) + b"\n")
        reply = await c.recv()
    except (ConnectionError, asyncio.IncompleteReadError):
        reply = None
    assert reply is None or reply["code"] == "BAD_MESSAGE"
    with contextlib.suppress(ConnectionError):
        assert await c.recv() is None  # and the connection really is closed
    # the server itself is still healthy for other clients
    d = await connect(server)
    await d.send({"type": "ping"})
    assert (await d.recv())["type"] == "pong"
    await d.close()


async def test_max_clients(running):
    server, _ = await running(max_clients=1)
    a = await connect(server)
    await a.send({"type": "ping"})
    assert (await a.recv())["type"] == "pong"
    b = await connect(server)
    assert (await b.recv())["code"] == "RISK_REJECTED"
    await a.close()


async def test_retry_after_reconnect_is_idempotent(running):
    server, broker = await running()
    msg = {"type": "order", "id": "same", "action": "BUY", "symbol": "AAPL", "qty": 2}
    c1 = await connect(server)
    await c1.send(msg)
    await c1.recv()
    await c1.close()
    c2 = await connect(server)
    await c2.send(msg)
    assert (await c2.recv())["duplicate"] is True
    assert len(broker.submitted) == 1
    await c2.close()


async def test_client_disconnect_before_fill_does_not_crash(running):
    server, _ = await running()
    c = await connect(server)
    await c.send({"type": "order", "id": "1", "action": "BUY", "symbol": "AAPL", "qty": 1})
    await c.close()
    await asyncio.sleep(0.05)
    c2 = await connect(server)
    await c2.send({"type": "ping"})
    assert (await c2.recv())["type"] == "pong"
    await c2.close()


async def test_stop_does_not_hang_with_connected_client(running):
    server, _ = await running()
    c = await connect(server)
    await c.send({"type": "ping"})
    await c.recv()
    await asyncio.wait_for(server.stop(), 3)  # regression: used to wait for the client forever
    assert await c.recv() is None
