# IBKR-to-MT5 Bridge

[![CI](https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Status: alpha](https://img.shields.io/badge/status-alpha-orange)

Trade on **Interactive Brokers (IBKR)** from **MetaTrader 5** (MT5).

MT5 has no native IBKR support. This project fills the gap with a small, local, risk-checked
bridge:

```
┌───────────────┐  JSON lines over TCP   ┌──────────────────────┐   ib_async    ┌──────────────┐
│  MT5 terminal │ ─────────────────────▶ │  ibkr-mt5-bridge     │ ────────────▶ │ TWS / IB     │ ─▶ IBKR
│  IBKRBridge EA│ ◀───────────────────── │  (Python, asyncio)   │ ◀──────────── │ Gateway      │
└───────────────┘   acks, fills, errors  └──────────────────────┘   API socket  └──────────────┘
                                           risk checks · symbol map ·
                                           idempotency · kill switch
```

The EA watches your MT5 account and forwards every deal. The bridge validates it, converts lots
to broker units, applies your risk limits, and places the order on IBKR. Fills and errors come
back to MT5.

> ⚠️ **Alpha software. Trading involves substantial risk of loss.** Read
> [docs/risk-disclosure.md](docs/risk-disclosure.md) and test on a **paper account** first.
> See [Project status](#project-status) for exactly what has and has not been verified.

## Features

- **Safe by default**: starts in `sim` mode (no broker), binds to `127.0.0.1` only, refuses remote
  binding without an auth token.
- **Idempotent**: every order carries an id; retries and reconnects never double-trade
  (SQLite-backed, survives restarts).
- **Risk layer**: max order size, max net position (global and per symbol), orders/minute,
  symbol allow-list, and a **kill switch** (runtime message or a file on disk).
- **Symbol mapping**: stocks, forex (`CASH`), futures, CFDs; lot-size conversion; broker-suffix
  stripping (`EURUSD.m` → `EURUSD`).
- **Orders**: market, limit, stop; DAY/GTC/IOC; optional SL/TP brackets; close and close-all.
- **Resilient**: automatic IBKR reconnect with exponential backoff; clean shutdown on
  SIGINT/SIGTERM.
- **Observable**: structured logs (plain or JSON), `status` and `positions` queries.
- **Dry-run**: connect to IBKR and exercise the whole pipeline without sending orders.
- **Typed, tested, linted**: `mypy --strict`, `ruff`, 92 tests including real-socket
  end-to-end tests.

## Quick start (2 minutes, no IBKR needed)

```bash
git clone https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge.git
cd IBKR-to-MT5-Bridge
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e .

cp config.example.toml config.toml
ibkr-mt5-bridge check-config -c config.toml
ibkr-mt5-bridge run -c config.toml                    # sim mode: nothing reaches IBKR
```

In a second terminal:

```bash
python examples/python_client.py
```

You will see an `ack`, a `Filled` event, a duplicate replayed without a second trade, a
`positions` report, and a close. Then follow the guides to go live:

1. [Getting started](docs/getting-started.md): end-to-end walkthrough
2. [IBKR setup](docs/ibkr-setup.md): enable the API in TWS / IB Gateway
3. [MT5 setup](docs/mt5-setup.md): install the EA, allow the socket
4. [Symbol mapping](docs/symbol-mapping.md): teach the bridge your instruments

## Documentation

| Topic | Page |
|---|---|
| Overview and index | [docs/index.md](docs/index.md) |
| Getting started | [docs/getting-started.md](docs/getting-started.md) |
| Architecture and design decisions | [docs/architecture.md](docs/architecture.md) |
| Wire protocol reference | [docs/protocol.md](docs/protocol.md) |
| Configuration reference | [docs/configuration.md](docs/configuration.md) |
| IBKR (TWS / Gateway) setup | [docs/ibkr-setup.md](docs/ibkr-setup.md) |
| MT5 setup | [docs/mt5-setup.md](docs/mt5-setup.md) |
| EA reference | [docs/ea-reference.md](docs/ea-reference.md) |
| Symbol mapping and lot sizes | [docs/symbol-mapping.md](docs/symbol-mapping.md) |
| Risk management and kill switch | [docs/risk-management.md](docs/risk-management.md) |
| Deployment (systemd, Docker, Windows, Wine) | [docs/deployment.md](docs/deployment.md) |
| Security | [docs/security.md](docs/security.md) |
| Cookbook (recipes) | [docs/cookbook.md](docs/cookbook.md) |
| Troubleshooting | [docs/troubleshooting.md](docs/troubleshooting.md) |
| FAQ | [docs/faq.md](docs/faq.md) |
| Testing and paper-trading checklist | [docs/testing.md](docs/testing.md) |
| Development guide | [docs/development.md](docs/development.md) |
| Glossary | [docs/glossary.md](docs/glossary.md) |
| Roadmap and known limitations | [docs/roadmap.md](docs/roadmap.md) |
| Risk disclosure | [docs/risk-disclosure.md](docs/risk-disclosure.md) |

## CLI

```text
ibkr-mt5-bridge run -c config.toml [--mode sim|ibkr] [--dry-run]
ibkr-mt5-bridge check-config -c config.toml
ibkr-mt5-bridge symbols -c config.toml [SYMBOL ...]
ibkr-mt5-bridge send '{"type":"status"}' [--host H --port P --token T]
```

## Project status

Honest accounting of what is verified, as of v0.1.0:

| Component | Status |
|---|---|
| Protocol, config, symbols, risk, idempotency, engine, TCP server, CLI | ✅ Covered by automated tests (92), `mypy --strict` and `ruff` clean |
| Simulated broker (`mode = "sim"`) | ✅ Exercised end to end, including the real CLI process |
| IBKR broker (`mode = "ibkr"`, `ib_async`) | ✅/⚠️ **Partly field-tested** against IB Gateway 10.50 on a paper account (2026-12-09): connect, status, positions, dry-run, real forex orders and fills, rejection reasons, risk limits, kill switch, duplicate protection across restarts. **Not yet tested:** stocks filling (US market was closed), limit-order cancel, bracket orders, futures, and disconnect/reconnect. See [docs/testing.md](docs/testing.md#field-test-results). |
| MT5 Expert Advisor (`mql5/IBKRBridge.mq5`) | ⚠️ **Not yet compiled or run inside MetaTrader.** Compile it in MetaEditor and test on a demo account. |
| Windows / macOS | ⚠️ Python parts are portable; only developed and tested on Linux so far |

Known limitations are listed in [docs/roadmap.md](docs/roadmap.md). Please report what you find.

## Contributing

Contributions are welcome: bug reports, IBKR/MT5 field testing, docs, and code. Start with
[CONTRIBUTING.md](CONTRIBUTING.md). Security issues: see [SECURITY.md](SECURITY.md). By
participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

[Apache License 2.0](LICENSE). This project is not affiliated with, endorsed by, or sponsored by
Interactive Brokers or MetaQuotes. "Interactive Brokers", "IBKR", "MetaTrader" and "MT5" are
trademarks of their respective owners. This software is provided as is, with no warranty and no
financial advice; see [docs/risk-disclosure.md](docs/risk-disclosure.md).
