# FAQ

### Why do I need a bridge? Can't MT5 connect to IBKR directly?
No. MT5 only trades through brokers that run a MetaTrader server. IBKR doesn't offer that, but
it has a socket API. The bridge translates between the two.

### Does this show IBKR prices/charts in MT5?
No. It is an **execution** bridge: trades made in MT5 are mirrored to IBKR. Charts and EAs run on
whatever market data your MT5 broker supplies. (Reflecting IBKR data into MT5 is on the
[roadmap](roadmap.md) as an idea only.)

### So what is MT5 trading on?
Typically a **demo** account (or any MT5 broker). The EA copies each deal to IBKR, which is where
the real execution happens. If your MT5 account is also live, you are trading *both*. Intended
or not, make sure that's what you want.

### Can I use it with EAs/strategies I already have?
Yes. The bridge EA mirrors **all** deals on the account, regardless of which EA or you made them.
Use `InpMagicFilter` to mirror just one EA's trades.

### Will fills match between MT5 and IBKR?
Not exactly. Prices, slippage, spreads, and timing differ. The EA sends quantity and direction,
not prices. Expect the *direction and size* to match, not P&L.

### What about stop-loss and take-profit?
By default exits are mirrored as ordinary deals: when MT5 closes a trade (including by its own
SL/TP), the EA mirrors the closing deal. Optionally `InpSendSLTP` sends brackets to IBKR, but
that has an **orphan-order risk** ([EA reference](ea-reference.md)).

### Does it work with hedging accounts?
Yes, with a caveat: IBKR holds one **net** position per contract, so opposing MT5 legs net out
at IBKR. The net exposure matches.

### What happens if the bridge or IBKR is down when I trade?
The deal is **not** mirrored and not replayed in v0.1. You'll see an Alert/log in MT5. After any
outage, compare `positions` with MT5. Reconciliation is on the roadmap.

### Is it safe to run live?
It's alpha software. Run the [paper checklist](testing.md), start tiny, set
[risk limits](risk-management.md), and read the [risk disclosure](risk-disclosure.md).

### Which IBKR products are supported?
Stocks/ETFs (`STK`), forex (`CASH`), futures (`FUT`), CFDs (`CFD`). Not yet: options, bonds,
crypto, spot metals/commodities (use futures). See [symbol mapping](symbol-mapping.md).

### Which port do I use for IBKR?
TWS paper 7497, TWS live 7496, Gateway paper 4002, Gateway live 4001. These are IBKR defaults;
check your API settings.

### Can the bridge run in Docker / on a VPS / on Windows?
Yes: see [Deployment](deployment.md). Keep TWS/Gateway, the bridge and MT5 on the same host if
possible.

### Do I need to keep TWS/Gateway open?
Yes. The bridge talks to a running, logged-in TWS or Gateway. It reconnects after restarts but
can't log in for you.

### Can several MT5 terminals share one bridge?
Yes, up to `max_clients`. Ids include the account login so they don't collide. Risk limits (rate,
position) are shared across all of them, since they apply to the one IBKR account.

### Can I use something other than MT5?
Yes. Anything that can send newline-delimited JSON over TCP works. See [protocol](protocol.md) and
`examples/python_client.py`.

### Is my IBKR password handled by the bridge?
No. You log into TWS/Gateway yourself. The bridge only connects to its local API socket.

### Why Python and not pure MQL5?
Reliability and testability; see [architecture](architecture.md#why-a-separate-process-and-not-a-pure-mql5-solution).

### How do I stop everything *right now*?
1. Engage the [kill switch](risk-management.md#kill-switch) (blocks new exposure).
2. Flatten in TWS (or send `{"type":"order","id":"x1","action":"CLOSE_ALL"}`).
3. Detach the EA / stop the bridge.

### How do I contribute or report a bug?
See [CONTRIBUTING.md](../CONTRIBUTING.md). For security issues: [SECURITY.md](../SECURITY.md).
