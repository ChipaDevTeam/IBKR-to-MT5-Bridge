"""Asyncio TCP server speaking the newline-delimited JSON protocol."""

from __future__ import annotations

import asyncio
import hmac
import logging
from typing import Any

from . import PROTOCOL_VERSION, __version__
from .config import ServerConfig
from .engine import Engine
from .protocol import MAX_LINE_BYTES, ErrorCode, ProtocolError, decode_line, encode, reject

log = logging.getLogger(__name__)


class BridgeServer:
    def __init__(self, cfg: ServerConfig, engine: Engine) -> None:
        self.cfg = cfg
        self.engine = engine
        self._server: asyncio.Server | None = None
        self._clients = 0
        self._writers: set[asyncio.StreamWriter] = set()

    @property
    def port(self) -> int:
        assert self._server is not None and self._server.sockets
        return int(self._server.sockets[0].getsockname()[1])

    async def start(self) -> None:
        self._server = await asyncio.start_server(
            self._on_client, self.cfg.host, self.cfg.port, limit=MAX_LINE_BYTES
        )
        log.info("bridge listening on %s:%s", self.cfg.host, self.port)

    async def serve_forever(self) -> None:
        assert self._server is not None
        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            for w in list(self._writers):  # wait_closed() blocks until clients leave
                w.close()
            await self._server.wait_closed()

    # -- per connection ---------------------------------------------------------------------
    async def _on_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        if self._clients >= self.cfg.max_clients:
            log.warning("rejecting %s: max_clients reached", peer)
            writer.write(encode(reject(ErrorCode.RISK_REJECTED, "too many clients")))
            await _close(writer)
            return
        self._clients += 1
        self._writers.add(writer)
        log.info("client connected: %s", peer)
        authed = not self.cfg.auth_token

        def emit(msg: dict[str, Any]) -> None:
            if not writer.is_closing():
                writer.write(encode(msg))

        try:
            while True:
                try:
                    timeout = self.cfg.idle_timeout_s or None
                    line = await asyncio.wait_for(reader.readline(), timeout)
                except TimeoutError:
                    log.info("client %s idle; closing", peer)
                    break
                except (asyncio.LimitOverrunError, ValueError):
                    emit(reject(ErrorCode.BAD_MESSAGE, "message too large"))
                    break
                if not line:
                    break
                try:
                    msg = decode_line(line)
                except ProtocolError as exc:
                    emit(reject(exc.code, exc.message))
                    continue

                if msg.get("type") == "hello":
                    authed = self._check_auth(msg) or authed
                    if not authed:
                        emit(reject(ErrorCode.UNAUTHORIZED, "bad or missing token"))
                        break
                    emit(
                        {
                            "type": "hello_ack",
                            "version": __version__,
                            "protocol": PROTOCOL_VERSION,
                            "mode": self.engine.cfg.mode,
                            "broker": self.engine.broker.name,
                            "broker_connected": self.engine.broker.connected,
                        }
                    )
                    await writer.drain()
                    continue

                if not authed:
                    emit(reject(ErrorCode.UNAUTHORIZED, "send 'hello' with token first"))
                    break

                await self.engine.handle(msg, emit)
                await writer.drain()
        except (ConnectionResetError, BrokenPipeError):
            pass
        finally:
            self._clients -= 1
            self._writers.discard(writer)
            log.info("client disconnected: %s", peer)
            await _close(writer)

    def _check_auth(self, msg: dict[str, Any]) -> bool:
        if not self.cfg.auth_token:
            return True
        token = str(msg.get("token", ""))
        return hmac.compare_digest(token.encode(), self.cfg.auth_token.encode())


async def _close(writer: asyncio.StreamWriter) -> None:
    try:
        writer.close()
        await writer.wait_closed()
    except (ConnectionError, OSError):
        pass
