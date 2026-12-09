# Architecture

## Components

```
                         ┌────────────────────────────── bridge process ──────────────────────────────┐
 MT5 EA ──TCP──▶  server │  decode ─▶ auth ─▶ Engine ─▶ RiskManager ─▶ SymbolMap ─▶ Broker           │
   ▲                     │                      │           (limits)     (lots→units)   │              │
   │                     │                      ▼                                       ▼              │
   │   ack / reject      │               IdempotencyStore (SQLite)           ┌── SimBroker (tests/sim) │
   └─────────────────────│◀── events ◀── Engine ◀── broker event callback ◀──┴── IBBroker (ib_async)  │
                         └─────────────────────────────────────────────────────────┬──────────────────┘
                                                                                   ▼
                                                                         TWS / IB Gateway ─▶ IBKR
```

| Module | Responsibility |
|---|---|
| `protocol.py` | Message schema, validation, error codes, line codec. Pure functions, no I/O. |
| `config.py` | TOML + environment loading, strict key checking, safety validation. |
| `symbols.py` | MT5 symbol → IBKR contract spec; lots ↔ units; suffix stripping. |
| `risk.py` | Pre-trade checks and the kill switch. |
| `state.py` | `id → response` store (SQLite) giving idempotency across restarts. |
| `broker.py` | `Broker` protocol, `OrderIntent`/`PositionInfo`, and the in-memory `SimBroker`. |
| `ib_broker.py` | The IBKR implementation using `ib_async`; reconnect logic. |
| `engine.py` | Orchestration: one request in, one response out, plus async events. |
| `server.py` | asyncio TCP server: framing, auth handshake, client limits, shutdown. |
| `cli.py` | `run`, `check-config`, `symbols`, `send`. |

The dependency direction is one-way: `protocol`/`symbols`/`config` have no dependency on
brokers or the network, and `engine` depends only on the `Broker` protocol, which is why nearly
everything is testable without IBKR.

## Life of an order

1. **Frame**: the server reads one `\n`-terminated line (max 64 KiB) and decodes JSON.
2. **Auth**: if `auth_token` is set, the first message must be `hello` with the right token
   (constant-time compare). Otherwise the connection is closed.
3. **Parse**: `parse_order` validates every field (types, finiteness, SL/TP geometry) and
   rejects with `BAD_MESSAGE`. Nothing downstream sees unvalidated data.
4. **Idempotency**: if the `id` was seen, the stored response is replayed with
   `"duplicate": true`. No second order is ever placed, and rejects are replayed too.
5. **Kill switch / connectivity**: blocked if the kill switch is on (closes are allowed by
   default) or the broker is disconnected.
6. **Resolve**: the symbol is resolved (`UNKNOWN_SYMBOL` if unmapped), checked against
   `allowed_symbols`, and lots become units, rounded *down* to the unit step and rejected below
   the minimum.
7. **Risk**: order size, rate limit, and projected net position (using live broker positions).
8. **Submit**: the broker places the order and returns its order id.
9. **Respond**: the engine **emits the `ack` first**, then any broker events that arrived while
   it was submitting (a fast fill can race the return). Clients therefore always see
   `ack` → `event(s)`.
10. **Persist**: the response is stored under the order id.
11. **Events**: later status changes (`Submitted`, `PartiallyFilled`, `Filled`, `Cancelled`, ...)
    are pushed to the connection that placed the order.

## Key design decisions

### Why a separate process and not a pure MQL5 solution?
IBKR's API is a binary socket protocol with a large surface (contract qualification, order
state, reconnection). `ib_async` implements it well; reimplementing it in MQL5 would be fragile.
A tiny EA plus a Python process is far easier to test, log, and secure.

### Why newline-delimited JSON over TCP?
It's trivially produced by MQL5 (`SocketSend`), debuggable with `nc`, and language-agnostic.
See [protocol](protocol.md).

### Why mirror *deals*, not positions?
An MT5 deal's type is the real executed direction (closing a long is a `SELL` deal). Mirroring
each deal as an independent `BUY`/`SELL` reproduces the same **net** exposure on IBKR for netting
accounts, hedging accounts, and reversals, with no special cases. IBKR holds one net position
per contract, so a hedged MT5 book nets out on the IBKR side by design.

### Why idempotency keys instead of exactly-once delivery?
Exactly-once over a socket is impossible; at-least-once with deduplication is achievable. The EA
derives the id from the MT5 deal ticket and account login (`mt5-<login>-<deal>`), so even a
re-sent message after a crash is harmless.

### Why does the bridge keep serving when IBKR is down?
So the EA gets an immediate, explicit `NOT_CONNECTED` reject instead of a hung socket, and so
the bridge recovers by itself when TWS/Gateway returns (exponential backoff, 2 s to 60 s).

### Why default `kill_switch_blocks_closes = false`?
In an emergency you want to *reduce* risk, not be locked in. The switch blocks new exposure;
closing orders still pass. Flip the option if your policy is "freeze everything".

## Concurrency model

Single asyncio event loop. The IBKR client (`ib_async`) shares that loop. SQLite calls are
short and synchronous behind a lock. Per-connection state is local to the handler coroutine, so
there is no shared mutable state between clients except the engine's pending-event map and the
risk manager's rate window (both mutated only on the loop thread).

## Failure modes and behaviour

| Failure | Behaviour |
|---|---|
| EA disconnects mid-order | Order proceeds; events for it are dropped (logged). On reconnect, resend the same id to get the stored ack. |
| Bridge restarts | `state_db` (if a file) keeps ids; in-flight IBKR orders continue at the broker. Events for them are no longer routed. |
| IBKR connection drops | Background reconnect with backoff; new orders get `NOT_CONNECTED` meanwhile. |
| Malformed line | `BAD_JSON`/`BAD_MESSAGE` reply; the connection stays open. |
| Oversized line (>64 KiB) | `BAD_MESSAGE` and the connection is closed. |
| Unexpected exception | `INTERNAL` reject, full traceback in the log; the server keeps running. |
| SIGTERM/SIGINT | Stops accepting, closes clients, disconnects from IBKR, closes the store. |

## Extending

- **New broker**: implement the `Broker` protocol in `broker.py` (5 methods) and wire it into
  `cli.build_broker`. The engine and tests need no changes.
- **New message type**: add a branch in `Engine._dispatch` and document it in
  [protocol](protocol.md).
- **New risk check**: add a method to `RiskManager` and call it from `Engine._open`.
