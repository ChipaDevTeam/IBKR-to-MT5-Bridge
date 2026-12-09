# IBKR setup (TWS / IB Gateway)

The bridge talks to Interactive Brokers through the **IBKR API** exposed by either:

- **TWS** (Trader Workstation): full desktop GUI, handy while testing.
- **IB Gateway**: lighter, headless-friendly, preferred for unattended running.

Either works with the bridge; both expose the same socket API.

> IBKR's own documentation is the authority for its software; menu names change between
> releases. The steps below match current TWS / Gateway but check IBKR's *TWS API* docs if
> something looks different.

## 1. Get a paper-trading account

Paper trading is available to IBKR clients from the account management portal. Use it for all
testing. A paper account has its **own username** and its own ports. Paper market data and
positions are separate from your live account.

## 2. Install and log in

Install TWS or IB Gateway from IBKR, and log in with the **paper** credentials. The login
screen has a *Paper Trading* mode/toggle; make sure it is selected.

## 3. Enable the API

In TWS: *File → Global Configuration → API → Settings*
In Gateway: *Configure → Settings → API → Settings*

| Setting | Value | Why |
|---|---|---|
| **Enable ActiveX and Socket Clients** | ✅ on | Without this, connections are refused. |
| **Socket port** | note it (see table) | Must match `[ib] port`. |
| **Read-Only API** | ❌ off | Read-only blocks order placement. (Leave on to test `positions` safely.) |
| **Allow connections from localhost only** | ✅ on (keep) | The bridge runs on the same machine. |
| **Trusted IPs** | `127.0.0.1` | Avoids the "accept incoming connection" popup. |
| Precautions → **Bypass order precautions for API orders** | optional | Without it TWS may show confirmation dialogs for large/odd orders, which would block an unattended bridge. Review what you're bypassing first. |

### Default ports

| Software | Paper | Live |
|---|---|---|
| TWS | `7497` | `7496` |
| IB Gateway | `4002` | `4001` |

Put the right number in `[ib] port`. Connecting to a **live** port connects to your **real money
account**. Double-check `port` before changing `dry_run` to `false`.

## 4. Pick a client id

`[ib] client_id` must be unique among everything connected to that TWS/Gateway. If another
tool uses id `11`, the second connection kicks the first or errors with *"client id is already in
use"*. Choose something unusual (e.g. `47`).

## 5. Multiple accounts

If your login has several accounts (e.g. advisor/FA, or a master with sub-accounts), set
`[ib] account = "DU1234567"` so orders and positions are scoped to the right one.

## 6. Market data and contracts

- Placing orders generally doesn't require a market-data subscription, but **limit/stop prices
  are only as good as your knowledge of the market**: the bridge does not check prices against
  quotes.
- Contracts are resolved ("qualified") by IBKR on each order. If IBKR can't uniquely resolve a
  contract you get `UNKNOWN_SYMBOL`. Add `primary_exchange`, `currency`, or `expiry` to the
  mapping. See [Symbol mapping](symbol-mapping.md).

## 7. Daily restarts, logins and 2FA

TWS and Gateway **restart or log off on a schedule** (and live accounts normally require
two-factor authentication on login). For unattended use:

- Configure auto-restart rather than auto-logoff in the software's lock-and-exit settings.
- The bridge reconnects automatically (2 s → 60 s backoff) once the API is back, but it cannot
  complete a login or 2FA prompt for you.
- Community tools such as [IBC](https://github.com/IbcAlpha/IBC) automate Gateway/TWS start-up
  and login. They are independent of this project; evaluate them and their security
  implications yourself.
- While the API is down, orders are rejected with `NOT_CONNECTED`. They are not queued. See
  [Troubleshooting](troubleshooting.md).

## 8. Sizing constraints worth knowing

- **Stocks**: the bridge sends whole shares (it rounds fractional lots *down*).
- **Forex**: IBKR enforces minimum order sizes that vary by currency pair and may reject
  small or odd-lot sizes. Check IBKR's current published table and set `min_units` / `unit_step`
  for each forex symbol to match.
- **Futures**: contracts expire; the mapping needs a concrete `expiry`, and you roll it yourself
  (see [Symbol mapping](symbol-mapping.md)).
- **Regulatory**: product availability (CFDs, certain ETFs, futures) depends on your jurisdiction
  and account permissions. If IBKR says you lack permission, the order surfaces as a
  `Rejected` event with IBKR's message.

## 9. Verify the connection

```bash
ibkr-mt5-bridge run -c config.toml            # mode = "ibkr", dry_run = true
ibkr-mt5-bridge send '{"type":"status"}'      # "broker_connected": true
ibkr-mt5-bridge send '{"type":"positions"}'   # should match TWS "Portfolio"
```

Then continue with the [paper-trading checklist](testing.md).

## Common errors

| Symptom | Likely cause |
|---|---|
| `initial IBKR connection failed: ... refused` | TWS/Gateway not running, API not enabled, or wrong port. |
| Connects, then immediately disconnects | Duplicate `client_id`, or an *accept incoming connection* dialog is waiting in TWS. |
| `Rejected` event, IB error 201 | IBKR rejected the order (permissions, size, price, market closed). Read the message. |
| `UNKNOWN_SYMBOL` from IBKR | Contract ambiguous or doesn't exist. Add exchange/currency/expiry. |
| `NOT_CONNECTED` for hours at night | Scheduled TWS/Gateway restart/log-off. See §7. |
