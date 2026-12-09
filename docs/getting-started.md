# Getting started

A guided path in three parts. Do them in order; each part ends with a checkpoint so you know it
worked before moving on.

**Prerequisites**: Python 3.11+, and for parts 2-3 an IBKR account (a free **paper** account is
ideal) plus MetaTrader 5 on the same machine (or reachable, see
[Deployment](deployment.md)).

---

## Part 1: Run the bridge in simulator mode

No IBKR, no MT5. This proves the bridge itself works on your machine.

```bash
git clone https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge.git
cd IBKR-to-MT5-Bridge
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e .
cp config.example.toml config.toml
```

Validate the config and see how symbols map:

```bash
ibkr-mt5-bridge check-config -c config.toml
ibkr-mt5-bridge symbols -c config.toml
```

Start the bridge (leave it running):

```bash
ibkr-mt5-bridge run -c config.toml
```

You should see `MODE=sim: orders are NOT sent to IBKR` and `bridge listening on 127.0.0.1:9000`.

In another terminal, run the example client:

```bash
python examples/python_client.py
```

**Checkpoint**: the client prints an `ack`, an `event` with `"status":"Filled"`, a second `ack`
with `"duplicate":true`, a `positions` message, and a closing `ack` and fill.

You can also poke it by hand:

```bash
ibkr-mt5-bridge send '{"type":"status"}'
ibkr-mt5-bridge send '{"type":"order","id":"t1","action":"BUY","symbol":"EURUSD","qty":0.1}'
ibkr-mt5-bridge send '{"type":"positions"}'
```

(`0.1` lots of `EURUSD` becomes 10,000 EUR; see [Symbol mapping](symbol-mapping.md).)

---

## Part 2: Connect to an IBKR paper account

1. **Enable the API in TWS or IB Gateway** and note the port. Step by step in
   [IBKR setup](ibkr-setup.md). Defaults: TWS paper `7497`, Gateway paper `4002`.
2. Edit `config.toml`:

   ```toml
   mode = "ibkr"
   dry_run = true          # <-- start here: connect, read positions, send NO orders
   state_db = "bridge-state.db"

   [ib]
   port = 7497             # match your TWS/Gateway paper port
   client_id = 11
   ```

3. Start the bridge and watch the log:

   ```bash
   ibkr-mt5-bridge run -c config.toml
   ```

   Expected: `connected to IBKR 127.0.0.1:7497 (clientId=11)`.
4. Query it:

   ```bash
   ibkr-mt5-bridge send '{"type":"status"}'      # broker_connected should be true
   ibkr-mt5-bridge send '{"type":"positions"}'   # your real paper positions
   ```

**Checkpoint (dry run)**: `broker_connected: true`, positions match what TWS shows. Sending an
order now returns an `ack` and an event with `"status":"DryRun"`, and **nothing** appears in TWS.

**Checkpoint (live paper)**: set `dry_run = false`, restart, send a 1-share order for a symbol
in your map, and confirm it appears in TWS's order/trade log:

```bash
ibkr-mt5-bridge send '{"type":"order","id":"paper-1","action":"BUY","symbol":"AAPL","qty":1}'
```

Do **not** point at a live account until you have worked through the
[paper-trading checklist](testing.md).

---

## Part 3: Attach MetaTrader 5

1. Copy `mql5/IBKRBridge.mq5` into your MT5 data folder under `MQL5/Experts/`
   (*File → Open Data Folder*), then compile it in MetaEditor (F7).
2. Allow the socket: *Tools → Options → Expert Advisors → Allow WebRequest for listed URL* and
   add `127.0.0.1`.
3. Attach the EA to any chart, enable **Algo Trading**, and keep *Mirror deals* on.
4. Place a small trade on your MT5 **demo** account.

**Checkpoint**: the Experts tab shows `IBKRBridge -> {...}` then `IBKRBridge <- {"type":"ack"...}`,
and the bridge log shows the order.

Full details, screenshots-worth of options, and pitfalls are in [MT5 setup](mt5-setup.md) and the
[EA reference](ea-reference.md).

---

## What next?

- Set sensible limits: [Risk management](risk-management.md)
- Map the instruments you trade: [Symbol mapping](symbol-mapping.md)
- Run it unattended: [Deployment](deployment.md) and [Security](security.md)
- Something wrong? [Troubleshooting](troubleshooting.md)
