"""Configuration loading (TOML file + environment overrides)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from .symbols import SymbolMap

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class ConfigError(ValueError):
    pass


@dataclass(slots=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 9000
    auth_token: str = ""
    max_clients: int = 4
    idle_timeout_s: float = 0  # 0 disables
    allow_remote: bool = False


@dataclass(slots=True)
class IBConfig:
    host: str = "127.0.0.1"
    port: int = 7497
    client_id: int = 11
    account: str = ""
    readonly: bool = False
    connect_timeout_s: float = 10.0
    reconnect_initial_s: float = 2.0
    reconnect_max_s: float = 60.0


@dataclass(slots=True)
class RiskConfig:
    max_order_units: float = 0  # 0 disables each limit
    max_position_units: float = 0
    max_orders_per_minute: int = 30
    allowed_symbols: list[str] = field(default_factory=list)
    kill_switch_file: str = ""
    kill_switch_blocks_closes: bool = False
    per_symbol_max_position_units: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class BridgeConfig:
    mode: str = "sim"  # "sim" (no broker) or "ibkr"
    dry_run: bool = False  # connect to IBKR but never send orders
    state_db: str = ":memory:"
    log_level: str = "INFO"
    log_json: bool = False
    server: ServerConfig = field(default_factory=ServerConfig)
    ib: IBConfig = field(default_factory=IBConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    symbols: SymbolMap = field(default_factory=SymbolMap)


_ENV = {
    "IBKR_BRIDGE_MODE": ("mode", str),
    "IBKR_BRIDGE_DRY_RUN": ("dry_run", "bool"),
    "IBKR_BRIDGE_LOG_LEVEL": ("log_level", str),
    "IBKR_BRIDGE_STATE_DB": ("state_db", str),
    "IBKR_BRIDGE_ALLOW_REMOTE": ("server.allow_remote", "bool"),
    "IBKR_BRIDGE_HOST": ("server.host", str),
    "IBKR_BRIDGE_PORT": ("server.port", int),
    "IBKR_BRIDGE_AUTH_TOKEN": ("server.auth_token", str),
    "IBKR_HOST": ("ib.host", str),
    "IBKR_PORT": ("ib.port", int),
    "IBKR_CLIENT_ID": ("ib.client_id", int),
    "IBKR_ACCOUNT": ("ib.account", str),
}


def _to_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


_T = TypeVar("_T")


def _build(cls: type[_T], data: dict[str, Any], section: str) -> _T:
    known = set(cls.__dataclass_fields__)  # type: ignore[attr-defined]
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"[{section}] unknown key(s): {', '.join(sorted(unknown))}")
    return cls(**data)


def from_dict(raw: dict[str, Any], env: dict[str, str] | None = None) -> BridgeConfig:
    """Build a validated :class:`BridgeConfig` from a parsed TOML dict."""
    raw = {k: (dict(v) if isinstance(v, dict) else v) for k, v in raw.items()}
    env = dict(os.environ) if env is None else env

    top = {k: v for k, v in raw.items() if k not in {"server", "ib", "risk", "symbols"}}
    server = _build(ServerConfig, raw.get("server", {}), "server")
    ib = _build(IBConfig, raw.get("ib", {}), "ib")
    risk = _build(RiskConfig, raw.get("risk", {}), "risk")
    symbols = SymbolMap.from_config(raw.get("symbols", {}))
    cfg = _build(BridgeConfig, top, "bridge")
    cfg.server, cfg.ib, cfg.risk, cfg.symbols = server, ib, risk, symbols

    for var, (target, kind) in _ENV.items():
        if var not in env:
            continue
        value: Any = _to_bool(env[var]) if kind == "bool" else kind(env[var])  # type: ignore[operator]
        obj: Any = cfg
        *parents, leaf = target.split(".")
        for p in parents:
            obj = getattr(obj, p)
        setattr(obj, leaf, value)

    validate(cfg)
    return cfg


def validate(cfg: BridgeConfig) -> None:
    if cfg.mode not in {"sim", "ibkr"}:
        raise ConfigError("mode must be 'sim' or 'ibkr'")
    if not 1 <= cfg.server.port <= 65535:
        raise ConfigError("server.port must be 1-65535")
    if cfg.server.host not in LOOPBACK and not cfg.server.allow_remote:
        raise ConfigError(
            f"server.host={cfg.server.host!r} is not loopback. Set server.allow_remote=true "
            "and a strong server.auth_token if you really want to expose the bridge."
        )
    if cfg.server.host not in LOOPBACK and len(cfg.server.auth_token) < 16:
        raise ConfigError("non-loopback binding requires an auth_token of at least 16 characters")
    if cfg.mode == "ibkr" and not 1 <= cfg.ib.port <= 65535:
        raise ConfigError("ib.port must be 1-65535")
    if cfg.risk.max_orders_per_minute < 0:
        raise ConfigError("risk.max_orders_per_minute must be >= 0")


def load(path: str | Path | None, env: dict[str, str] | None = None) -> BridgeConfig:
    """Load configuration from ``path`` (or defaults if ``None``)."""
    raw: dict[str, Any] = {}
    if path is not None:
        p = Path(path)
        try:
            with p.open("rb") as fh:
                raw = tomllib.load(fh)
        except FileNotFoundError:
            raise ConfigError(f"config file not found: {p}") from None
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"invalid TOML in {p}: {exc}") from exc
    return from_dict(raw, env)
