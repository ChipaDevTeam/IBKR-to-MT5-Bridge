# Testing

Two kinds of testing: the **automated suite** (does the code do what it says) and the **paper
trading checklist** (does the whole chain behave with real IBKR and MT5). Passing the first does
**not** substitute for the second. In particular the IBKR adapter and the MT5 EA are only
verifiable against the real software.

## Automated tests

```bash
pip install -e ".[dev]"
pytest                      # ~90 tests, < 2 s
ruff check . && ruff format --check .
mypy                        # strict
```

| File | Covers |
|---|---|
| `tests/test_protocol.py` | Decoding/encoding, every validation rule, SL/TP geometry, MQL5 trailing NUL. |
| `tests/test_symbols.py` | Lot conversion, rounding, float noise, suffix stripping, futures validation. |
| `tests/test_config.py` | Defaults, strict keys, remote-bind rules, env overrides, TOML errors. |
| `tests/test_risk.py` | Rate window, size/position limits (including reductions), kill switch variants. |
| `tests/test_engine.py` | Whole order pipeline against `SimBroker`: idempotency, closes, close-all, kill switch semantics, concurrent duplicates, ack-before-event ordering. |
| `tests/test_server.py` | Real TCP sockets: handshake, auth, garbage input, oversize lines, client limit, reconnect idempotency, clean shutdown. |
| `tests/test_state_and_cli.py` | SQLite persistence/pruning, CLI commands, `send` against a live server. |

**What is mocked:** only the broker (`SimBroker`). Sockets, JSON, SQLite, and config are real.
**What is not covered:** `ib_broker.py` (needs TWS/Gateway) and the `.mq5` file (needs MetaTrader).

Run a single test: `pytest tests/test_engine.py -k kill_switch -x`.

## Manual smoke test (no IBKR)

```bash
ibkr-mt5-bridge run -c config.example.toml &
python examples/python_client.py
```

## Paper-trading checklist

Use an **IBKR paper account** and an **MT5 demo account**. Tick each box; if one fails, stop and
fix before continuing. Use tiny sizes. Record results; they're valuable bug reports.

### A. Connectivity (dry run)

- [ ] `mode = "ibkr"`, `dry_run = true`, paper port. Bridge logs `connected to IBKR`.
- [ ] `status` → `broker_connected: true`.
- [ ] `positions` matches TWS (empty account → empty list).
- [ ] Send a BUY: `ack` + `DryRun` event, **nothing** appears in TWS.
- [ ] Stop TWS/Gateway: `status` shows `broker_connected: false`; orders get `NOT_CONNECTED`.
- [ ] Start TWS/Gateway again: the bridge reconnects without a restart.

### B. Basic execution (`dry_run = false`)

- [ ] 1-share market BUY of a mapped stock: `ack`, then `Filled`; appears in TWS; `positions` shows +1.
- [ ] Same **id** again: `ack` with `"duplicate": true`; **no** second order in TWS.
- [ ] Restart the bridge (with a file `state_db`), resend the same id: still `duplicate`.
- [ ] `CLOSE` the position: flat in TWS and in `positions`.
- [ ] SELL (short) then close with a BUY. (Needs short permissions.)
- [ ] Limit order away from the market: `Submitted`, rests in TWS; cancel it in TWS and observe `Cancelled`.
- [ ] A symbol that isn't mapped: `UNKNOWN_SYMBOL`.

### C. Sizing

- [ ] Forex: `0.1` lots of a mapped pair → the expected units in TWS (check against your
      `lot_size`/minimums). Note any IBKR size rejection and set `min_units`/`unit_step`.
- [ ] `0.4` lots of a stock → rejected (below minimum). `2.9` → 2 shares.
- [ ] Futures (if used): the right contract month and multiplier in TWS.

### D. Risk limits: deliberately trip each

- [ ] `max_order_units`: send one order over the limit → `RISK_REJECTED`; broker untouched.
- [ ] `max_position_units`: build to the limit, send one more → rejected; a reducing order still passes.
- [ ] `max_orders_per_minute`: burst past the limit → rejected; passes again after a minute.
- [ ] `allowed_symbols`: a mapped but not allowed symbol → rejected.
- [ ] Kill switch (file **and** `kill` message): entries blocked; a position-reducing SELL still passes.

### E. MT5 end to end (demo)

- [ ] EA connects (`IBKRBridge: connected` in the Experts tab).
- [ ] Open a 0.01-lot trade in MT5 → matching order at IBKR, `ack` + `Filled` in the log.
- [ ] Close it in MT5 → the opposite order at IBKR; flat on both sides.
- [ ] Partial close → matching partial at IBKR.
- [ ] Reverse a position (long → short in one deal) → IBKR ends with the right net.
- [ ] Hedging account only: open long and short in the same symbol → IBKR shows the **net**.
- [ ] `InpLotMult = 0.5` → half size at IBKR.
- [ ] Wrong token on the EA → Alert with `UNAUTHORIZED`.
- [ ] Stop the bridge, make an MT5 trade, restart: confirm the deal was **not** mirrored
      (documented limitation) and that you can spot it by comparing `positions`.

### F. Soak

- [ ] Run for several days incl. a TWS/Gateway restart. No memory growth, reconnects work, logs readable.
- [ ] Only then consider a **small** live account, with the tightest limits from
      [Risk management](risk-management.md#recommended-starting-point).

## Reporting results

If you complete (part of) this checklist, please open an issue or PR noting your TWS/Gateway
version, MT5 build, OS, account type, and which boxes passed/failed. It directly improves the
status table in the README.

## Field test results

### 2026-12-09: IB Gateway 10.50, paper account, Linux, bridge 0.1.0 (+ fixes below)

Driven with the `ibkr-mt5-bridge send` CLI. The MT5 EA was **not** part of this run.

| Checklist item | Result |
|---|---|
| A: connect, `status`, `positions`, dry-run order, nothing reaches IBKR | ✅ pass |
| A: IBKR down then back up, auto-reconnect | ⏳ not run (needs a Gateway restart/login) |
| B: real order accepted by IBKR with the request id as `orderRef` | ✅ pass (AAPL; market closed, queued with warning 399, then cancelled) |
| B: market order fill, `positions`, duplicate id, duplicate after restart | ✅ pass (EURUSD SELL 0.25 lot filled at 1.08708) |
| B: partial close | ✅ pass (BUY 0.24 lot) |
| B: stock fill, limit order cancel | ⏳ not run (US market closed; the bridge has no cancel message) |
| C: forex lot to units | ✅ pass (0.25 lot = 25,000 EUR; IBKR odd-lot warning for 1,000 shown) |
| D: `max_order_units`, `max_position_units`, `allowed_symbols` | ✅ pass |
| D: kill switch blocks growth, lets reducing orders through the bridge | ✅ pass |
| E, F: MT5 end to end, soak | ⏳ not run |

Bugs found by this run and fixed: IBKR's `Inactive` status was treated as final, so the
rejection reason that follows it never reached the client; IB warning 399 was reported as a
`ValidationError` event instead of a `Warning`; the server only started listening after the IBKR
connection finished.

Account-side findings (not bridge bugs): a EUR-base paper account holding only EUR cannot **buy**
EUR.USD or fully close a short in it. IBKR refuses with *Error 201, FX trade would expose account
to currency leverage*, because the round trip costs slightly more USD than the sale produced. A
slightly smaller buy goes through, so a small residual stays open. See
[Troubleshooting](troubleshooting.md#4-ibkr-rejects-or-doesnt-fill).
