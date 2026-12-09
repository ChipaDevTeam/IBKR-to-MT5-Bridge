# Risk management

The bridge has a pre-trade risk layer (`risk.py`). Every order passes it **before** it can reach
the broker. These are *guard rails against mistakes and runaway automation*, not a substitute
for sensible position sizing or for IBKR's own account protections.

## The checks, in order

| # | Check | Config | Rejects with |
|---|---|---|---|
| 1 | Kill switch (exits that reduce the position still pass) | `kill_switch_file`, `kill` message | `KILL_SWITCH` |
| 2 | Broker connected | n/a | `NOT_CONNECTED` |
| 3 | Symbol known | `[symbols]` | `UNKNOWN_SYMBOL` |
| 4 | Symbol allowed | `allowed_symbols` | `RISK_REJECTED` |
| 5 | Minimum size (after lot conversion) | `min_units` | `RISK_REJECTED` |
| 6 | Max order size | `max_order_units` | `RISK_REJECTED` |
| 7 | Rate limit | `max_orders_per_minute` | `RISK_REJECTED` |
| 8 | Max net position | `max_position_units`, per-symbol | `RISK_REJECTED` |

Rejections are returned immediately with a human-readable message, logged, and stored (so a
retry of the same id replays the same rejection).

## Settings in detail

### `max_order_units`
Largest single order, in **units** (shares / base currency / contracts), not lots. Protects
against a fat-finger or a wrong `lot_size` (e.g. a mapping that turns 1 lot into 1,000,000
units). Applies to opening orders.

### `max_position_units` and `per_symbol_max_position_units`
Caps the **net** position per symbol, using live positions from the broker. The check looks at
the *projected* position (`current + this order`):

- Orders that **reduce** `|position|` are always allowed, even if you are already over the
  limit, so you can always get out.
- A flip through zero is allowed when the resulting `|position|` is no larger than before.
- Per-symbol entries (keyed by MT5 name) override the global value.

### `max_orders_per_minute`
Sliding 60-second window across **all clients**. Catches EAs stuck in a loop. Only orders that
passed the earlier checks count. Set `0` to disable.

### `allowed_symbols`
An explicit allow-list (case-insensitive MT5 names). If non-empty, anything else is rejected,
even if mapped. A useful second lock on top of the map.

### Kill switch

Blocks **new exposure** immediately. Three ways:

```bash
# 1. File: needs no client or message, is checked on every order, and survives restarts.
touch /var/lib/ibkr-mt5-bridge/STOP          # on
rm    /var/lib/ibkr-mt5-bridge/STOP          # off     (needs kill_switch_file in config)

# 2. Runtime message (resets on restart):
ibkr-mt5-bridge send '{"type":"kill","on":true}'
ibkr-mt5-bridge send '{"type":"kill","on":false}'

# 3. Check:
ibkr-mt5-bridge send '{"type":"status"}'     # "kill_switch": true
```

While the switch is on, these still work so you can always flatten:

- `CLOSE` and `CLOSE_ALL`;
- plain `BUY`/`SELL` orders that **strictly reduce** the net position without flipping it. This
  matters because the EA mirrors exits as ordinary `SELL`/`BUY` deals.

These are blocked: any order that opens, grows, or **flips** a position.

Set `kill_switch_blocks_closes = true` for a total freeze that blocks exits as well. Use it
only if you would rather stay in a position than let anything through.

## What the bridge does **not** do

Be explicit about the gaps so you cover them elsewhere:

- **No P&L or drawdown limits**; it never looks at account equity or realised loss.
- **No price sanity checks** (collars, max slippage). Market orders fill at whatever IBKR gives.
- **No market-hours awareness.** IBKR will reject or queue per its own rules.
- **No exposure/notional or margin check**: limits are in units, not currency value.
- **No cancel of resting orders** (including bracket children) when you close; see the
  [EA reference](ea-reference.md).
- **No protection from a wrong symbol mapping** beyond the size caps. Verify with
  `ibkr-mt5-bridge symbols`.

Use IBKR's own tools too: account-level trading permissions, **Order Presets** and precautions
in TWS, and Risk Navigator / margin settings.

## Recommended starting point

For first live (small!) sessions:

```toml
[risk]
max_order_units = 10                # a few shares / one micro-lot-equivalent
max_position_units = 20
max_orders_per_minute = 6
allowed_symbols = ["AAPL"]          # exactly what you are testing
kill_switch_file = "/var/lib/ibkr-mt5-bridge/STOP"
```

Loosen gradually, one limit at a time, after each limit has been observed doing its job on paper.
To observe a limit working, deliberately trip it (see the [testing checklist](testing.md)).
