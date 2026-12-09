"""Minimal reference client for the bridge protocol (what the MT5 EA does, in Python).

python examples/python_client.py                # talks to 127.0.0.1:9000
python examples/python_client.py --token SECRET
"""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid


async def main(host: str, port: int, token: str) -> None:
    reader, writer = await asyncio.open_connection(host, port)

    async def send(obj: dict) -> None:
        writer.write(json.dumps(obj).encode() + b"\n")
        await writer.drain()

    async def recv(n: int = 1) -> None:
        for _ in range(n):
            line = await asyncio.wait_for(reader.readline(), 5)
            print("<-", line.decode().strip())

    await send({"type": "hello", "token": token, "client": "python-example"})
    await recv()

    order_id = f"example-{uuid.uuid4().hex[:8]}"
    await send({"type": "order", "id": order_id, "action": "BUY", "symbol": "AAPL", "qty": 1})
    await recv(2)  # ack + (in sim mode) an immediate Filled event

    await send({"type": "order", "id": order_id, "action": "BUY", "symbol": "AAPL", "qty": 1})
    await recv()  # same id again -> replayed ack with "duplicate": true, no second trade

    await send({"type": "positions"})
    await recv()

    await send({"type": "order", "id": f"{order_id}-close", "action": "CLOSE", "symbol": "AAPL"})
    await recv(2)

    writer.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--token", default="")
    a = ap.parse_args()
    asyncio.run(main(a.host, a.port, a.token))
