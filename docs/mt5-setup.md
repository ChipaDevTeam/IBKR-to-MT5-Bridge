# MT5 setup

> ⚠️ The Expert Advisor (`mql5/IBKRBridge.mq5`) has **not yet been compiled or run inside
> MetaTrader** by the maintainers. Expect to find issues; use a **demo** account, and please
> report what you find (see [CONTRIBUTING](../CONTRIBUTING.md)).

## What the EA does

It runs on a chart, opens a TCP connection to the bridge, and for every deal on the MT5
account (`OnTradeTransaction` → `DEAL_ADD`) it sends one `order` message. Details in the
[EA reference](ea-reference.md).

## 1. Install the EA

1. In MT5: *File → Open Data Folder*.
2. Copy `mql5/IBKRBridge.mq5` into `MQL5/Experts/`.
3. Open it in **MetaEditor** (F4 from MT5, or double-click) and **Compile** (F7). Fix any
   compiler errors/warnings and report them as an issue.
4. Back in MT5, press *Ctrl+N* (Navigator) → *Refresh*; the EA appears under *Expert Advisors*.

## 2. Allow the socket address

MQL5 will refuse network connections unless the target is whitelisted:

*Tools → Options → Expert Advisors* →

- ✅ **Allow algorithmic trading**
- ✅ **Allow WebRequest for listed URL**, then add `127.0.0.1` (if it doesn't connect, also try
  `http://127.0.0.1`). If the bridge runs on another host, add that address instead.

Whitelisting applies to the terminal, not to a single EA.

## 3. Attach to a chart

1. Open any chart (the symbol doesn't matter; the EA mirrors **all** deals on the account).
2. Drag **IBKRBridge** onto it. In the *Common* tab tick **Allow Algo Trading**.
3. In *Inputs*, set at least `InpPort` (and `InpToken` if the bridge has one).
4. Make sure the toolbar's **Algo Trading** button is green.

You should see in the *Experts* tab: `IBKRBridge: connected to 127.0.0.1:9000`.

## 4. Test with a demo trade

1. Make sure the bridge is running (`mode = "sim"` first!).
2. Place a tiny market order on the demo account.
3. Experts tab should show:
   ```
   IBKRBridge -> {"type":"order","id":"mt5-<login>-<deal>","action":"BUY","symbol":"EURUSD","qty":0.01000000}
   IBKRBridge <- {"type":"ack","id":"...","status":"accepted",...}
   IBKRBridge <- {"type":"event","id":"...","status":"Filled",...}
   ```
4. Close the trade; a matching `SELL` should be sent.

A `reject` pops up as an **Alert** window so you cannot miss it.

## Account type: netting vs hedging

| MT5 account | What happens |
|---|---|
| **Netting** | One position per symbol; deals map directly to IBKR's single net position. |
| **Hedging** | You can hold long and short in the same symbol simultaneously. IBKR cannot: the opposing legs **net out** at IBKR. The net exposure matches MT5's net, but you will not see two separate positions at IBKR. |

Because each deal is mirrored as its own `BUY`/`SELL`, the *net* result at IBKR is correct in
both cases. See [architecture](architecture.md#why-mirror-deals-not-positions).

## MT5 on Linux (Wine)

MT5 runs under Wine (the MetaQuotes installer script or distro packages). Notes:

- Sockets from Wine to `127.0.0.1` reach Linux-native services, so a bridge running natively on
  the host is reachable from the EA with `InpHost = 127.0.0.1`.
- TWS/Gateway can run natively on Linux; no need to run them under Wine.
- Keep the EA's terminal running; Wine prefix updates or a closed terminal stop mirroring.

## Running the bridge on another machine

Possible but increases risk; read [Security](security.md) first. Requirements: bridge
`server.host` non-loopback + `allow_remote = true` + `auth_token`; the EA's `InpHost` /
`InpToken` set to match; the address added to MT5's allowed list; firewall restricted to the MT5
machine. Prefer an SSH tunnel or VPN so the bridge keeps listening on loopback.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `cannot connect to 127.0.0.1:9000` | Bridge not running; wrong port; address not in the allowed list. |
| Alert `REJECT ... UNAUTHORIZED` | `InpToken` ≠ `server.auth_token`. |
| Alert `REJECT ... UNKNOWN_SYMBOL` | Add the symbol to `[symbols.map]` or set `InpStripSuffix`/`strip_suffixes`. |
| Nothing is sent on trades | Algo Trading button off, EA not "Allow Algo Trading", or `InpMirror`/`InpMagicFilter` excludes the deal. |
| Deals made while the bridge was down are missing | By design in v0.1 there is **no replay of missed deals**. See [roadmap](roadmap.md). Reconcile with `positions`. |

More in [Troubleshooting](troubleshooting.md).
