# Development guide

## Setup

```bash
git clone https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge.git
cd IBKR-to-MT5-Bridge
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

Python 3.11+ is required. CI runs 3.11, 3.12 and 3.13.

## Everyday commands

```bash
make test        # pytest
make lint        # ruff check + ruff format --check
make format      # ruff format + ruff check --fix
make typecheck   # mypy (strict)
make check       # all of the above, same as CI
make run         # start the bridge in sim mode with config.example.toml
```

(Without `make`, see the `Makefile` for the plain commands.)

## Repository layout

```
src/ibkr_mt5_bridge/
  protocol.py     message schema + validation + codec   (pure)
  config.py       TOML/env loading and safety validation
  symbols.py      MT5 symbol → IBKR contract, lots ↔ units (pure)
  risk.py         pre-trade checks, kill switch
  state.py        SQLite idempotency store
  broker.py       Broker protocol, OrderIntent, SimBroker
  ib_broker.py    IBKR implementation (ib_async)
  engine.py       orchestration of one request
  server.py       asyncio TCP server
  cli.py          command line
mql5/IBKRBridge.mq5   the MT5 Expert Advisor
examples/             reference client
tests/                pytest suite (async, real sockets, SimBroker)
docs/                 this documentation
deploy/               systemd unit
```

Read [Architecture](architecture.md) first; it explains why the layers are separate.

## Conventions

- **Type everything.** `mypy --strict` must pass. `ib_async` is imported lazily inside
  `IBBroker` so the rest of the package imports (and tests) without it being used.
- **Validate at the edge.** All external input is parsed in `protocol.py`; the engine can trust
  an `OrderRequest`.
- **Fail closed, with a code.** Raise `ProtocolError(ErrorCode.X, "message")` rather than
  returning partial results. Messages are shown to humans; make them actionable.
- **No silent fallbacks around money.** If something is ambiguous (symbol, size), reject.
- **Keep the engine broker-agnostic.** Broker specifics belong in a `Broker` implementation.
- **Logging**: `log.info` for order lifecycle, `log.warning` for recoverable trouble, never log
  tokens.
- Line length 100; `ruff format` is the formatter.

## Adding a feature: worked examples

### A new risk check
1. Add a method to `RiskManager` raising `ProtocolError(ErrorCode.RISK_REJECTED, ...)`.
2. Add config in `RiskConfig` (unknown keys are rejected, so it must exist there) and
   `config.example.toml`.
3. Call it from `Engine._open` in the right order.
4. Unit test it in `tests/test_risk.py` and test it through the engine in `tests/test_engine.py`.
5. Document it in [configuration](configuration.md) and [risk management](risk-management.md).

### A new message type
1. Add a branch to `Engine._dispatch`; return a dict with a `type`.
2. Add validation helpers in `protocol.py` if it has fields.
3. Test through `Engine.handle` and over the socket in `tests/test_server.py`.
4. Document it in [protocol](protocol.md); additive changes don't bump `PROTOCOL_VERSION`.

### A new broker
Implement the `Broker` protocol (`name`, `connected`, `set_event_handler`, `connect`,
`disconnect`, `submit`, `positions`), report fills via the event handler, and wire it up in
`cli.build_broker`. Reuse the engine tests by parameterising the `broker` fixture.

### A new instrument type
Add the `sec_type` to `symbols.SEC_TYPES`, map it to a contract in `IBBroker._contract`, document
the keys in [symbol mapping](symbol-mapping.md), and test the lot/rounding behaviour.

## Testing against real IBKR

Follow the [paper-trading checklist](testing.md). If you touch `ib_broker.py` or the EA, run the
relevant sections and say so in your PR. Reviewers can't run these for you.

## Debugging tips

- `log_level = "DEBUG"` and `mode = "sim"` isolates bridge bugs from IBKR bugs.
- `nc 127.0.0.1 9000` and paste JSON lines to speak the protocol by hand.
- `ibkr-mt5-bridge send '<json>'` does the same with the handshake handled.
- `python -X dev -m ibkr_mt5_bridge run -c config.toml` surfaces un-awaited coroutines and
  resource warnings.

## Releasing

1. Update `__version__` in `src/ibkr_mt5_bridge/__init__.py` and add a dated entry to
   [CHANGELOG.md](../CHANGELOG.md) (bump `PROTOCOL_VERSION` only for breaking wire changes).
2. `make check`.
3. Tag `vX.Y.Z`, push the tag, and create a GitHub release from the changelog entry.
4. (Optional) `python -m build` and upload to PyPI.

## Docs style

Be specific, show commands, state limitations plainly, and update the README's status table
whenever something changes from "untested" to "verified" (or the reverse).
