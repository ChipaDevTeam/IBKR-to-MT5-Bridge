# Configuration reference

Configuration is a single TOML file (default example: [`config.example.toml`](../config.example.toml)),
optionally overridden by environment variables. **Unknown keys are errors**, so typos can't
silently disable a safety setting.

```bash
ibkr-mt5-bridge check-config -c config.toml     # validate and print a summary
```

Precedence: **environment variable > config file > built-in default.** Validation (including the
security rules below) runs *after* overrides are applied.

## Top level

| Key | Default | Description |
|---|---|---|
| `mode` | `"sim"` | `"sim"`: built-in simulated broker, nothing reaches IBKR. `"ibkr"`: connect to TWS / IB Gateway. |
| `dry_run` | `false` | In `ibkr` mode: connect and read positions but **never submit orders**. Orders get an `ack` and a `DryRun` event. |
| `state_db` | `":memory:"` | SQLite path for the idempotency store. Use a real file in production, otherwise duplicate protection is lost on restart. |
| `log_level` | `"INFO"` | `DEBUG`, `INFO`, `WARNING`, `ERROR`. |
| `log_json` | `false` | Emit one JSON object per log line (for log shippers). |

## `[server]`: the socket the EA connects to

| Key | Default | Description |
|---|---|---|
| `host` | `"127.0.0.1"` | Bind address. Anything other than loopback requires `allow_remote = true` **and** a token of ≥16 characters. |
| `port` | `9000` | TCP port (1-65535). Must match the EA's `InpPort`. |
| `auth_token` | `""` | Shared secret. When set, clients must send `hello` with this token first. Compared in constant time. |
| `max_clients` | `4` | Concurrent connections; extra clients are rejected. |
| `idle_timeout_s` | `0` | Close connections silent for this long. `0` = never. If you set it, keep it larger than the EA's `InpPingSecs` (default 15). |
| `allow_remote` | `false` | Explicit opt-in to bind a non-loopback address. See [Security](security.md). |

## `[ib]`: the TWS / IB Gateway connection (`mode = "ibkr"`)

| Key | Default | Description |
|---|---|---|
| `host` | `"127.0.0.1"` | Where TWS/Gateway runs. |
| `port` | `7497` | TWS paper `7497`, TWS live `7496`, Gateway paper `4002`, Gateway live `4001`. |
| `client_id` | `11` | API client id. Must be unique among everything connected to that TWS/Gateway. |
| `account` | `""` | Account code (e.g. `DU1234567`). Required if the login has multiple accounts (FA / sub-accounts). |
| `readonly` | `false` | Connect read-only (IBKR will refuse orders). |
| `connect_timeout_s` | `10` | Per connection attempt. |
| `reconnect_initial_s` | `2` | First reconnect delay; doubles each failure. |
| `reconnect_max_s` | `60` | Reconnect delay cap. |

## `[risk]`: pre-trade checks

Full semantics and recommended values in [Risk management](risk-management.md).

| Key | Default | Description |
|---|---|---|
| `max_order_units` | `0` | Reject any single order larger than this many **units**. `0` disables. |
| `max_position_units` | `0` | Reject orders that would grow the net position in a symbol beyond this. `0` disables. |
| `per_symbol_max_position_units` | `{}` | Table of per-symbol overrides, keyed by MT5 symbol, e.g. `AAPL = 500`. |
| `max_orders_per_minute` | `30` | Sliding-window cap across all clients. `0` disables. |
| `allowed_symbols` | `[]` | If non-empty, only these MT5 symbols may trade (case-insensitive). |
| `kill_switch_file` | `""` | If this path exists, new orders are blocked. |
| `kill_switch_blocks_closes` | `false` | If `true`, the kill switch also blocks `CLOSE`/`CLOSE_ALL`. |

## `[symbols]`: instrument mapping

Full guide: [Symbol mapping](symbol-mapping.md).

| Key | Default | Description |
|---|---|---|
| `strip_suffixes` | `[]` | Suffixes your MT5 broker appends (`".m"`, `".US"`, `"-ECN"`); removed before lookup. |
| `default_stock` | `false` | Treat unmapped alphanumeric symbols as US stocks on `SMART`. Convenient, but risky. Prefer explicit mapping. |
| `default_currency` | `"USD"` | Currency used by `default_stock`. |

### `[symbols.map.<MT5SYMBOL>]`

| Key | Default | Description |
|---|---|---|
| `sec_type` | `"STK"` | `STK` stock/ETF, `CASH` forex, `FUT` future, `CFD`. |
| `ib_symbol` | same as MT5 name | IBKR symbol. For `CASH` this is the **base** currency (`EUR` for EURUSD). |
| `exchange` | `SMART` (`IDEALPRO` for `CASH`) | IBKR routing exchange. |
| `currency` | `"USD"` | Contract currency. For `CASH` this is the **quote** currency. |
| `primary_exchange` | none | Disambiguates stocks listed on several venues (e.g. `"NASDAQ"`). |
| `expiry` | none | **Required for `FUT`**: `YYYYMM` or `YYYYMMDD`. |
| `multiplier` | none | `FUT` multiplier (e.g. `"50"` for ES). |
| `lot_size` | `1` (`100000` for `CASH`) | Units per MT5 lot. |
| `min_units` | `1` | Smallest order the bridge will send; below it the order is rejected. |
| `unit_step` | `1` | Order sizes are rounded **down** to a multiple of this. |

## Environment variables

| Variable | Overrides |
|---|---|
| `IBKR_BRIDGE_MODE` | `mode` |
| `IBKR_BRIDGE_DRY_RUN` (`1/true/yes/on`) | `dry_run` |
| `IBKR_BRIDGE_LOG_LEVEL` | `log_level` |
| `IBKR_BRIDGE_STATE_DB` | `state_db` |
| `IBKR_BRIDGE_ALLOW_REMOTE` (`1/true/yes/on`) | `server.allow_remote` |
| `IBKR_BRIDGE_HOST` / `IBKR_BRIDGE_PORT` | `server.host` / `server.port` |
| `IBKR_BRIDGE_AUTH_TOKEN` | `server.auth_token` |
| `IBKR_HOST` / `IBKR_PORT` | `ib.host` / `ib.port` |
| `IBKR_CLIENT_ID` | `ib.client_id` |
| `IBKR_ACCOUNT` | `ib.account` |

Put `IBKR_BRIDGE_AUTH_TOKEN` in the environment (or a systemd `EnvironmentFile`) rather than
in a file that gets committed. `config.toml` is git-ignored by default.

## Validation rules (enforced at startup)

- `mode` must be `sim` or `ibkr`.
- `server.port` and (in `ibkr` mode) `ib.port` must be 1-65535.
- Non-loopback `server.host` needs `allow_remote = true` **and** `auth_token` ≥ 16 characters.
- `max_orders_per_minute` ≥ 0.
- Each symbol: valid `sec_type`; `FUT` has `expiry`; `lot_size`, `min_units`, `unit_step` > 0.
- Unknown keys anywhere → error naming the section.

## A production-leaning example

```toml
mode = "ibkr"
dry_run = false
state_db = "/var/lib/ibkr-mt5-bridge/state.db"
log_json = true

[server]
host = "127.0.0.1"
port = 9000
auth_token = ""            # set via IBKR_BRIDGE_AUTH_TOKEN
idle_timeout_s = 60

[ib]
port = 4001                # IB Gateway, live
client_id = 11
account = "U1234567"

[risk]
max_order_units = 200
max_position_units = 1000
max_orders_per_minute = 20
allowed_symbols = ["AAPL", "MSFT", "EURUSD"]
kill_switch_file = "/var/lib/ibkr-mt5-bridge/STOP"

[symbols]
strip_suffixes = [".m"]

[symbols.map.AAPL]
[symbols.map.MSFT]
[symbols.map.EURUSD]
sec_type = "CASH"
ib_symbol = "EUR"
currency = "USD"
```
