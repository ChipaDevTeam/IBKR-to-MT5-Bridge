# EA reference: `IBKRBridge.mq5`

> Status: written against the MQL5 reference; **not yet compiled or exercised inside
> MetaTrader**. See [MT5 setup](mt5-setup.md).

## Inputs

| Input | Default | Description |
|---|---|---|
| `InpHost` | `127.0.0.1` | Bridge address. Must be in MT5's allowed-URL list. |
| `InpPort` | `9000` | Bridge port (`[server] port`). |
| `InpToken` | `""` | Shared secret (`[server] auth_token`). |
| `InpMirror` | `true` | Forward every deal on the account. Turn off to connect without trading (e.g. to test). |
| `InpMagicFilter` | `-1` | Only mirror deals with this magic number. `-1` = all. Use it to mirror a single EA's trades. |
| `InpLotMult` | `1.0` | Multiplies the MT5 volume before sending. Scales exposure (e.g. `0.1` = a tenth). |
| `InpStripSuffix` | `""` | Removes this suffix from the MT5 symbol (e.g. `.m`). The bridge also has `strip_suffixes`; you only need one. |
| `InpSendSLTP` | `false` | Attach the position's SL/TP to opening orders. **Read the warning below.** |
| `InpTimerMs` | `250` | Socket polling period. |
| `InpPingSecs` | `15` | Heartbeat period; `0` disables. Keep below the bridge's `idle_timeout_s`. |

## Behaviour

### Connection
On start (and every 5 s after a failure) the EA connects, sends
`{"type":"hello","token":...,"client":"mt5-ea","account":<login>}`, then polls the socket
every `InpTimerMs`. Incoming lines are logged to the *Experts* tab; any `reject` raises an
Alert.

### Mirroring
`OnTradeTransaction` reacts to `TRADE_TRANSACTION_DEAL_ADD`. For each deal whose type is
`DEAL_TYPE_BUY` or `DEAL_TYPE_SELL` (balance, credit, commission rows etc. are ignored) and
that passes the magic filter, it sends:

```json
{"type":"order","id":"mt5-<login>-<dealTicket>","action":"BUY|SELL","symbol":"<symbol>","qty":<volume*InpLotMult>}
```

- **The deal type is the executed direction.** Closing a long is a `SELL` deal; closing a short
  is a `BUY` deal; a reversal is a single deal for the full volume. So mirroring each deal as
  `BUY`/`SELL` yields the same **net** exposure at IBKR for netting accounts, hedging accounts
  and reversals.
- **Partial fills** produce one deal each and are mirrored one by one.
- **Idempotent ids**: `mt5-<login>-<deal>` is unique per deal, so a duplicate send is harmless.
- All orders are **market** orders; pending orders are mirrored when they *execute*.

### SL/TP (`InpSendSLTP`)

When enabled, an *opening* deal also sends the position's `sl`/`tp`; the bridge turns them into
an IBKR OCA bracket of GTC child orders.

> ⚠️ **Orphan risk.** If you later close the position in MT5 (manually, or by MT5's own SL/TP),
> the mirrored closing order is a plain market order. The bracket children **remain active at
> IBKR** and could open an unwanted position when their price is reached. v0.1 does not cancel
> them. This is why the option defaults to off. Until cancellation is implemented
> ([roadmap](roadmap.md)), prefer to let MT5 manage exits and mirror them as deals.

## Known limitations

- **No replay of missed deals.** If the bridge/EA connection is down when a deal occurs, that
  deal is not mirrored and not retried. After an outage, compare positions (`positions`
  message vs MT5) and fix manually.
- **No feedback to MT5 beyond logs/alerts.** Fills are logged, not reflected in the terminal.
- **Slippage/price differences.** IBKR fills at IBKR's price; MT5's fill price is not sent.
- **Mirrors only deals on the account the EA is attached to** (any chart).
- **Unit mismatch risk.** MT5 lots are converted with the bridge's `lot_size` for that
  symbol. A wrong mapping means wrong size; verify with `ibkr-mt5-bridge symbols`.
- **Terminal must be running** and the EA attached; closing MT5 stops mirroring.

## Message log cheatsheet

| Log line | Meaning |
|---|---|
| `IBKRBridge -> {...}` | An order was sent. |
| `IBKRBridge <- {"type":"ack"...}` | Bridge accepted and submitted it. |
| `IBKRBridge <- {"type":"event","status":"Filled"...}` | IBKR filled it. |
| `IBKRBridge REJECT: {...}` (Alert) | Bridge refused; read `code` and `message`. |
| `NOT SENT (disconnected)` | Socket was down; this deal was **not** mirrored. |
