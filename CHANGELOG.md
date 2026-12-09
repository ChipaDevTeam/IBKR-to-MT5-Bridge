# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/) (pre-1.0: minor versions may include breaking changes;
wire-protocol breaks bump `PROTOCOL_VERSION`).

## [Unreleased]

### Fixed
- IBKR `Inactive` is no longer treated as a final status, so the rejection reason that follows
  it reaches the client.
- IB warning 399 is reported as a `Warning` event instead of `ValidationError`.
- The server now starts listening before the IBKR connection completes.
- Event listeners are bounded (oldest dropped) instead of silently stopping at 10,000.

### Verified
- First field test against IB Gateway 10.50 on a paper account; see `docs/testing.md`.

## [0.1.0]: initial alpha

### Added
- Bridge server (asyncio, newline-delimited JSON over TCP) with optional shared-secret auth.
- Protocol v1: `hello`, `order` (`BUY`/`SELL`/`CLOSE`/`CLOSE_ALL`; market, limit, stop;
  DAY/GTC/IOC; optional SL/TP bracket), `positions`, `status`, `ping`, `kill`; responses `ack`,
  `event`, `reject`, with a documented error-code set.
- Ack-before-event ordering guarantee and an in-flight duplicate guard.
- Idempotency store (SQLite) so retries and restarts never double-trade.
- Risk layer: max order units, max net position (global and per symbol), orders per minute,
  symbol allow-list, kill switch (file or runtime message) that still lets position-reducing
  orders through.
- Symbol mapping for stocks, forex, futures and CFDs; lot-to-unit conversion with safe rounding;
  broker-suffix stripping.
- `SimBroker` (no-IBKR mode) and `IBBroker` (`ib_async`) with automatic reconnection and a
  `dry_run` mode.
- CLI: `run`, `check-config`, `symbols`, `send`.
- MT5 Expert Advisor `mql5/IBKRBridge.mq5` mirroring every deal (net-exposure correct for netting
  and hedging accounts).
- Strict TOML configuration with environment overrides and safety validation (loopback-only by
  default; remote binding requires opt-in and a token).
- Test suite (real sockets + simulator), `ruff`, `mypy --strict`, GitHub Actions CI, Dockerfile,
  docker-compose, hardened systemd unit.
- Documentation: getting started, architecture, protocol, configuration, IBKR/MT5 setup, EA
  reference, symbol mapping, risk management, deployment, security, cookbook, troubleshooting,
  FAQ, testing checklist, development guide, roadmap, glossary, risk disclosure.

### Known limitations
See [docs/roadmap.md](docs/roadmap.md#known-limitations-v01). Notably the IBKR adapter and the EA
have not yet been validated against live TWS/Gateway and MetaTrader.

[Unreleased]: https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge/releases/tag/v0.1.0
