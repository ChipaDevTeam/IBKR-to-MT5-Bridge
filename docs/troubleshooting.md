# Troubleshooting

Work from the outside in: **can the EA reach the bridge → can the bridge reach IBKR → is the
order accepted → does it fill?** Each section below is one link in that chain.

First, turn up the detail:

```toml
log_level = "DEBUG"
```

and keep a second terminal for probes:

```bash
ibkr-mt5-bridge send '{"type":"status"}'
```

## 1. The EA can't reach the bridge

| Symptom | Cause / fix |
|---|---|
| `status` from the CLI fails: `connection refused` | Bridge isn't running, or listens on another port. `ss -ltnp \| grep 9000` (Linux) / `netstat -ano \| findstr 9000` (Windows). |
| CLI works, EA says `cannot connect` | MT5 hasn't whitelisted the address: *Tools → Options → Expert Advisors → Allow WebRequest for listed URL*, add `127.0.0.1` (also try `http://127.0.0.1`). |
| EA connects, then `REJECT ... UNAUTHORIZED` | `InpToken` ≠ `[server] auth_token`. Whitespace counts. |
| Bridge refuses to start: `server.host ... is not loopback` | Intended. See [Security](security.md); set `allow_remote` and a ≥16-char token only if you must. |
| `address already in use` | Another process (or a previous bridge) holds the port; change `[server] port` and `InpPort`. |
| Connection closes after a while | `idle_timeout_s` is shorter than the EA's `InpPingSecs`; raise it or set it to `0`. |

## 2. The bridge can't reach IBKR

Log: `initial IBKR connection failed: ...` or repeated `reconnect failed`.

| Symptom | Cause / fix |
|---|---|
| `Connect call failed ... refused` | TWS/Gateway not running, not logged in, or the API is not enabled. See [IBKR setup](ibkr-setup.md). |
| Wrong port | Paper `7497` (TWS) / `4002` (Gateway); live `7496` / `4001`. |
| Connects then drops immediately | Duplicate `client_id`, or TWS is waiting on an *Accept incoming connection* dialog (add `127.0.0.1` to Trusted IPs). |
| Works by day, `NOT_CONNECTED` overnight | Scheduled TWS/Gateway restart/logoff, or 2FA timed out. The bridge reconnects by itself once the API is back. |
| `status` says `broker_connected:true` but orders fail | Account/permission issue at IBKR. Read the `Rejected` event message. |
| `TimeoutError` on connect | Raise `[ib] connect_timeout_s`; check firewalls and that the host is correct. |

## 3. Orders are rejected by the bridge

The `reject` message carries a `code` and a `message`. Look at the code in the
[protocol reference](protocol.md#error-codes). The common ones:

| Code | Typical cause | Fix |
|---|---|---|
| `UNKNOWN_SYMBOL` | Not in `[symbols.map]`; broker suffix not stripped | Map it; add `strip_suffixes`; check with `ibkr-mt5-bridge symbols -c config.toml SYM` |
| `RISK_REJECTED` "below minimum" | Lots × `lot_size` < `min_units` (e.g. 0.4 shares) | Send more lots, or adjust `lot_size`/`min_units` |
| `RISK_REJECTED` "exceeds max_order_units" | Wrong `lot_size`, or limit too tight | Verify the mapping first; then adjust the limit |
| `RISK_REJECTED` "rate limit" | Too many orders per minute | Investigate the sender; adjust if legitimate |
| `RISK_REJECTED` "projected position" | Would exceed `max_position_units` | Reduce, or raise deliberately |
| `KILL_SWITCH` | Switch on (file exists or `kill` message) | Remove the file / send `{"type":"kill","on":false}` |
| `NOT_CONNECTED` | See §2 | |
| `NO_POSITION` | `CLOSE` with nothing open at IBKR | Reconcile positions |
| `IN_FLIGHT` | Same `id` is mid-processing | Wait and resend the same id |
| `BAD_MESSAGE` | Field validation failed; message says which | Fix the sender |

> A rejected id stays rejected: resending the **same id** replays the stored reject. After you
> fix the cause, send a **new id**.

## 4. IBKR rejects or doesn't fill

Orders accepted by the bridge show up as `ack`, then an `event`. If the event is `Rejected`
(or the order sits in `Inactive`/`PreSubmitted`), the message includes IBKR's error code and text.

| IBKR message (approx.) | Meaning |
|---|---|
| "No security definition has been found" | Contract not resolvable: fix `exchange`/`currency`/`expiry` |
| "Order rejected - reason: ... permissions" | Account lacks permission for that product/market |
| "Order size is smaller than the minimum" | Forex or odd-lot minimum: raise `min_units`/`unit_step` |
| Error 201 "FX trade would expose account to currency leverage" | The trade would take a currency cash balance negative (e.g. a EUR-base account with only EUR buying EUR.USD, or closing a short that needs slightly more USD than it earned). Hold cash in the needed currency, or enable currency leverage in IBKR account settings if your account allows it. A partly smaller close can succeed. |
| Event `Inactive` then `Rejected` | Normal: IBKR sends `Inactive` first; the `Rejected` event right after carries the reason. |
| Event `Warning` | An IBKR order warning (e.g. queued until the market opens, odd lot). The order is still live. |
| "The exchange is closed" / order stays `PreSubmitted` | Market closed; `tif=DAY` orders queue or expire per IBKR rules |
| "Order held while securities are located" | Short-sale locate; see IBKR |
| Needs confirmation in TWS | Order precautions dialog. Review *Bypass order precautions for API orders* |

## 5. The numbers don't match

- **Wrong size**: run `ibkr-mt5-bridge symbols -c config.toml SYMBOL` and read
  `1 lot = N units`. Compare with your MT5 broker's contract size.
- **IBKR shows a different position than MT5**: hedging accounts net at IBKR
  ([MT5 setup](mt5-setup.md#account-type-netting-vs-hedging)); deals made while the bridge was down
  are not replayed; fractional lots were rounded down. Use the `positions` message to compare.
- **Different fill prices**: IBKR fills at IBKR's price; MT5's price isn't sent.
- **Leftover orders at IBKR after closing in MT5**: bracket children from `InpSendSLTP` aren't
  cancelled automatically ([EA reference](ea-reference.md#sltp-inpsendsltp)). Cancel in TWS.

## 6. Startup and config errors

| Message | Fix |
|---|---|
| `config error: [server] unknown key(s): prot` | Typo; keys are validated strictly. |
| `config error: invalid TOML in ...` | Syntax error; the message has the location. |
| `config error: symbol 'ES': FUT needs 'expiry'` | Add `expiry = "YYYYMM"`. |
| `ib_async is required for mode='ibkr'` | `pip install ib_async` (it's a declared dependency; reinstall the package). |

## 7. Still stuck?

1. `ibkr-mt5-bridge check-config -c config.toml`
2. Reproduce with `log_level = "DEBUG"` and `mode = "sim"` (does the problem persist without
   IBKR? If not, it is an IBKR-side issue).
3. Open an issue using the bug template and include: version (`ibkr-mt5-bridge --version`), mode,
   OS, sanitized config (**remove tokens and account numbers**), and the relevant log lines.
