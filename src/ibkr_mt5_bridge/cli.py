"""Command-line interface: ``ibkr-mt5-bridge {run,check-config,symbols,send,version}``."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
import sys
from collections.abc import Sequence
from typing import Any

from . import __version__
from .broker import Broker, SimBroker
from .config import BridgeConfig, ConfigError, load
from .engine import Engine
from .protocol import decode_line, encode
from .server import BridgeServer
from .state import IdempotencyStore

log = logging.getLogger("ibkr_mt5_bridge")


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out)


def setup_logging(level: str, as_json: bool) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        _JsonFormatter()
        if as_json
        else logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())


def build_broker(cfg: BridgeConfig) -> Broker:
    if cfg.mode == "sim":
        return SimBroker()
    from .ib_broker import IBBroker

    return IBBroker(cfg.ib, dry_run=cfg.dry_run)


async def run_bridge(cfg: BridgeConfig) -> None:
    broker = build_broker(cfg)
    store = IdempotencyStore(cfg.state_db)
    engine = Engine(cfg, broker, store)
    server = BridgeServer(cfg.server, engine)

    # Listen first: connecting to IBKR can take 10+ seconds, and the EA should get a clear
    # NOT_CONNECTED reject meanwhile rather than "connection refused".
    await server.start()
    if cfg.mode == "ibkr":
        log.warning("MODE=ibkr dry_run=%s ib=%s:%s", cfg.dry_run, cfg.ib.host, cfg.ib.port)
        try:
            await broker.connect()
        except Exception as exc:
            # Keep serving: orders are rejected with NOT_CONNECTED until a restart or the
            # broker's own reconnect loop recovers the link.
            log.error("initial IBKR connection failed: %s", exc)
    else:
        log.warning("MODE=sim: orders are NOT sent to IBKR")
        await broker.connect()

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stop.set))
    await stop.wait()
    log.info("shutting down")
    await server.stop()
    await broker.disconnect()
    store.close()


async def send_once(
    host: str, port: int, token: str, payload: dict[str, Any], wait_s: float
) -> list[dict[str, Any]]:
    reader, writer = await asyncio.open_connection(host, port)
    out: list[dict[str, Any]] = []
    try:
        writer.write(encode({"type": "hello", "token": token, "client": "cli"}))
        writer.write(encode(payload))
        await writer.drain()
        deadline = asyncio.get_running_loop().time() + wait_s
        while (remaining := deadline - asyncio.get_running_loop().time()) > 0:
            try:
                line = await asyncio.wait_for(reader.readline(), remaining)
            except TimeoutError:
                break
            if not line:
                break
            out.append(decode_line(line))
    finally:
        writer.close()
    return out


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ibkr-mt5-bridge", description=__doc__)
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="start the bridge server")
    run.add_argument("-c", "--config", help="path to config.toml")
    run.add_argument("--mode", choices=["sim", "ibkr"], help="override config mode")
    run.add_argument("--dry-run", action="store_true", help="connect to IBKR but send no orders")

    chk = sub.add_parser("check-config", help="validate a config file and print a summary")
    chk.add_argument("-c", "--config", required=True)

    sym = sub.add_parser("symbols", help="show how an MT5 symbol maps to IBKR")
    sym.add_argument("-c", "--config", required=True)
    sym.add_argument("symbol", nargs="*", help="symbols to resolve (default: all configured)")

    snd = sub.add_parser("send", help="send one message to a running bridge (for testing)")
    snd.add_argument("--host", default="127.0.0.1")
    snd.add_argument("--port", type=int, default=9000)
    snd.add_argument("--token", default="")
    snd.add_argument("--wait", type=float, default=2.0, help="seconds to wait for replies")
    snd.add_argument("json", help='message, e.g. \'{"type":"status"}\'')
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.cmd == "send":
            replies = asyncio.run(
                send_once(args.host, args.port, args.token, json.loads(args.json), args.wait)
            )
            for r in replies:
                print(json.dumps(r))
            return 0

        cfg = load(args.config)
        if args.cmd == "check-config":
            print(
                f"OK  mode={cfg.mode} listen={cfg.server.host}:{cfg.server.port} "
                f"ib={cfg.ib.host}:{cfg.ib.port} symbols={len(cfg.symbols.all())} "
                f"auth={'on' if cfg.server.auth_token else 'off'}"
            )
            return 0
        if args.cmd == "symbols":
            names = args.symbol or [s.mt5 for s in cfg.symbols.all()]
            for name in names:
                spec = cfg.symbols.resolve(name)
                print(
                    f"{name:12s} -> {spec.sec_type} {spec.ib_symbol} {spec.exchange}/"
                    f"{spec.currency}  1 lot = {spec.lot_size:g} units  min={spec.min_units:g}"
                )
            return 0
        if args.cmd == "run":
            if args.mode:
                cfg.mode = args.mode
            if args.dry_run:
                cfg.dry_run = True
            setup_logging(cfg.log_level, cfg.log_json)
            asyncio.run(run_bridge(cfg))
            return 0
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    except KeyError as exc:
        print(f"error: {exc.args[0]}", file=sys.stderr)
        return 2
    except (ConnectionError, OSError) as exc:
        print(f"connection error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
