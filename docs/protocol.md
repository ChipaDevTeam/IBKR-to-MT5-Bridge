# Wire protocol (version 1)

The bridge speaks **newline-delimited JSON** over TCP: one JSON object per line, UTF-8,
terminated by `\n`. Maximum line length is **64 KiB**. Any language can implement a client;
`examples/python_client.py` is a reference.

Everything is request/response plus asynchronous server pushes:

- Every client message gets **exactly one** immediate response (except `hello`, which gets
  `hello_ack`).
- Orders additionally produce zero or more `event` messages later, and **always after** their
  `ack`.

## Connection flow

```
client                                   bridge
  │── {"type":"hello","token":"..."} ───▶ │   (required only if auth_token is configured)
  │◀── {"type":"hello_ack",...} ───────── │
  │── {"type":"order",...} ─────────────▶ │
  │◀── {"type":"ack",...} ──────────────  │
  │◀── {"type":"event","status":"Filled"} │   (pushed later)
```

If an `auth_token` is configured and the first message is not a valid `hello`, the bridge sends
`reject UNAUTHORIZED` and closes the connection.

## Client → bridge messages

### `hello`
| Field | Type | Notes |
|---|---|---|
| `type` | `"hello"` | |
| `token` | string | Must equal `server.auth_token` when one is set. |
| `client` | string | Free-form label, logged. |

### `order`
| Field | Type | Required | Notes |
|---|---|---|---|
| `type` | `"order"` | yes | |
| `id` | string (1-128) | yes | **Idempotency key.** Reuse it to retry safely. |
| `action` | `BUY` `SELL` `CLOSE` `CLOSE_ALL` | yes | Case-insensitive. |
| `symbol` | string | yes, except `CLOSE_ALL` | MT5 symbol; resolved via the symbol map. |
| `qty` | number > 0 | for `BUY`/`SELL` | **Lots.** Optional for `CLOSE` (default: whole position). |
| `order_type` | `MARKET` `LIMIT` `STOP` | no (`MARKET`) | |
| `limit_price` | number | for `LIMIT` | `0` or omitted means unset. |
| `stop_price` | number | for `STOP` | |
| `sl` | number | no | Stop-loss price. Creates an IBKR bracket child (see note). |
| `tp` | number | no | Take-profit price. |
| `tif` | `DAY` `GTC` `IOC` | no (`DAY`) | |
| `comment` | string | no | Truncated to 64 chars. |

Validation rules:

- Numbers must be finite JSON numbers (strings and booleans are rejected).
- `sl`/`tp` of `0` mean "not set" (MT5 convention).
- For a `BUY`: `sl < tp`, and when an entry price is known (`LIMIT`/`STOP`): `sl < entry < tp`.
  Mirror image for `SELL`.
- `CLOSE` closes the **net** position in that symbol in the opposing direction; with `qty` it
  closes `min(qty, position)`.
- `CLOSE_ALL` closes every open position on the account, including ones not in the symbol map.

> **Brackets**: when `sl` or `tp` is present the bridge places an OCA bracket (GTC children)
> on IBKR. Closing the position later does **not** cancel those children in v0.1. See
> [roadmap](roadmap.md) and the [EA reference](ea-reference.md) for why the EA defaults to *not*
> sending SL/TP.

### `positions`
Returns the account's open positions. No fields.

### `status`
Returns bridge state. No fields.

### `ping`
`{"type":"ping","ts":<anything>}` → `{"type":"pong","ts":<same>}`.

### `kill`
`{"type":"kill","on":true}` turns the runtime kill switch on (or off with `false`). See
[risk management](risk-management.md).

## Bridge → client messages

### `hello_ack`
```json
{"type":"hello_ack","version":"0.1.0","protocol":1,"mode":"sim","broker":"sim","broker_connected":true}
```

### `ack`: order accepted by the broker layer
```json
{"type":"ack","id":"mt5-123-9001","status":"accepted","symbol":"EURUSD","ib_symbol":"EUR",
 "units":10000.0,"broker_order_id":"42"}
```
`ack` means the order was **submitted**, not filled. Wait for `event`s for the outcome.
A replayed response carries `"duplicate": true`. `CLOSE_ALL` acks carry a `closed` array
instead of a single symbol.

### `event`: order status update
```json
{"type":"event","id":"mt5-123-9001","status":"Filled","filled":10000.0,"remaining":0.0,
 "avg_price":1.0831,"broker_order_id":"42"}
```
`status` is IBKR's order status (`Submitted`, `PreSubmitted`, `PartiallyFilled`, `Filled`,
`Cancelled`, `Inactive`, `Rejected` for errors, ...), or `DryRun` in dry-run mode. `Warning` carries an IBKR order warning in `message` (e.g. the order is queued until the market opens); the order is still live. For
`CLOSE_ALL`, ids are suffixed `<id>:0`, `<id>:1`, ... one per closing order.

### `reject`: request refused
```json
{"type":"reject","id":"mt5-123-9001","code":"RISK_REJECTED","message":"order size 500 exceeds max_order_units 100"}
```
`id` is present when the failing message had one. A reject is final for that id: retrying the
same id replays the same reject. Use a **new id** after fixing the cause.

### `positions`
```json
{"type":"positions","positions":[
  {"symbol":"EURUSD","ib_symbol":"EUR","sec_type":"CASH","units":10000.0,"lots":0.1,"avg_cost":1.0831}
]}
```
`units` is signed (negative = short). `symbol` is reported in MT5 terms when the position matches
a mapped symbol, otherwise the IBKR symbol.

### `status`
```json
{"type":"status","version":"0.1.0","protocol":1,"mode":"ibkr","dry_run":false,"broker":"ibkr",
 "broker_connected":true,"kill_switch":false,"orders_seen":17}
```

### `pong`, `kill_ack`
`{"type":"pong","ts":...}` and `{"type":"kill_ack","active":true}`.

## Error codes

| Code | Meaning | Retry with same id? |
|---|---|---|
| `BAD_JSON` | Line was not valid JSON/UTF-8 | n/a (no id) |
| `BAD_MESSAGE` | Valid JSON, invalid fields or unknown `type` | Fix and use a new id |
| `UNAUTHORIZED` | Missing/incorrect token | Reconnect with `hello` |
| `UNKNOWN_SYMBOL` | Symbol not in `[symbols.map]` (and `default_stock` off) | Fix config, new id |
| `RISK_REJECTED` | Size, position, rate, allow-list or too-many-clients | Depends; new id |
| `KILL_SWITCH` | Kill switch active | After release, new id |
| `NOT_CONNECTED` | Bridge is not connected to the broker | Retry later, new id |
| `NO_POSITION` | `CLOSE`/`CLOSE_ALL` with nothing to close | n/a |
| `BROKER_ERROR` | Broker refused or failed the order | Inspect message, new id |
| `IN_FLIGHT` | Same `id` is still being processed (e.g. sent on two connections at once) | Wait, then resend the same id to get the stored response |
| `INTERNAL` | Bug in the bridge; check the log | Report it |

> Because rejects are stored, a **transient** reject (`NOT_CONNECTED`, `RISK_REJECTED` for the
> rate limit) with the same id will keep replaying. Generate a fresh id when you intentionally
> resubmit after a failure; the EA's deal-ticket ids are for *duplicate delivery*, not for
> resubmission policy.

## Versioning

`PROTOCOL_VERSION = 1`, reported in `hello_ack` and `status`. Additive changes (new optional
fields, new message types) do not bump it. Breaking changes will bump it and be listed in the
[changelog](../CHANGELOG.md). Clients should ignore unknown fields.

## Try it with netcat

```bash
printf '%s\n' '{"type":"ping","ts":1}' | nc 127.0.0.1 9000
```
