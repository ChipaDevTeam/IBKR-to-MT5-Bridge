# Cookbook

Short recipes. Each assumes the bridge is running and reachable on `127.0.0.1:9000`
(add `--token T` to `send` if you set an `auth_token`).

## Inspect and operate

```bash
# Is it healthy?
ibkr-mt5-bridge send '{"type":"status"}'

# What does IBKR say I hold (reported in MT5 symbols and lots)?
ibkr-mt5-bridge send '{"type":"positions"}'

# Engage / release the runtime kill switch
ibkr-mt5-bridge send '{"type":"kill","on":true}'
ibkr-mt5-bridge send '{"type":"kill","on":false}'

# Flatten everything (explicit CLOSE_ALL)
ibkr-mt5-bridge send '{"type":"order","id":"flat-001","action":"CLOSE_ALL"}'
```

Use a **new id** every time (`flat-002`, ...). An id that was already used replays its old result.

## Orders by hand

```bash
# 10 shares at market
ibkr-mt5-bridge send '{"type":"order","id":"m-1","action":"BUY","symbol":"AAPL","qty":10}'

# 0.1 lot EURUSD = 10,000 EUR (with the default lot_size)
ibkr-mt5-bridge send '{"type":"order","id":"m-2","action":"BUY","symbol":"EURUSD","qty":0.1}'

# Limit, good till cancelled
ibkr-mt5-bridge send '{"type":"order","id":"m-3","action":"BUY","symbol":"AAPL","qty":5,
  "order_type":"LIMIT","limit_price":150.25,"tif":"GTC"}'

# Limit with a bracket (SL below, TP above for a BUY)
ibkr-mt5-bridge send '{"type":"order","id":"m-4","action":"BUY","symbol":"AAPL","qty":5,
  "order_type":"LIMIT","limit_price":150,"sl":145,"tp":160}'

# Close half of a position
ibkr-mt5-bridge send '{"type":"order","id":"m-5","action":"CLOSE","symbol":"AAPL","qty":2}'
```

(Newlines inside the single-quoted JSON above are only for readability; send it on one line.)

## Mirror only one EA's trades

Set the EA input `InpMagicFilter` to that EA's magic number. All other deals are ignored.

## Run at half size

EA input `InpLotMult = 0.5`. Remember the bridge rounds **down** to whole units and rejects below
`min_units`; a 0.01-lot forex deal at half size is `0.005 × 100000 = 500` units, which IBKR will
likely reject as too small.

## Trade only a short list of symbols

```toml
[risk]
allowed_symbols = ["AAPL", "EURUSD"]
```

## Test an upgrade safely

```toml
mode = "ibkr"
dry_run = true
```
Restart, run your usual MT5 test trade, confirm `DryRun` events and no orders in TWS, then set
`dry_run = false`.

## Handle a broker suffix

MT5 broker uses `EURUSD.m` and `AAPL.US`:

```toml
[symbols]
strip_suffixes = [".m", ".US"]
```
Check: `ibkr-mt5-bridge symbols -c config.toml EURUSD.m AAPL.US`.

## Write a client in another language

All you need is a TCP socket and a JSON encoder. In pseudo-code:

```
sock = connect("127.0.0.1", 9000)
send_line(sock, {"type":"hello","token":TOKEN})
read_line(sock)                       # hello_ack
send_line(sock, {"type":"order","id":unique(),"action":"BUY","symbol":"AAPL","qty":1})
read_line(sock)                       # ack or reject
loop: read_line(sock)                 # events (Submitted/Filled/...), pongs, etc.
```
Rules: one JSON object per line, `\n` terminator, ≤64 KiB; make ids unique and stable across
retries; handle `reject` and `duplicate`. Details in the [protocol](protocol.md).

## Python client snippet

```python
import asyncio, json


async def buy(symbol: str, qty: float, order_id: str):
    r, w = await asyncio.open_connection("127.0.0.1", 9000)
    w.write(b'{"type":"hello"}\n')
    await r.readline()
    w.write(
        json.dumps(
            {"type": "order", "id": order_id, "action": "BUY", "symbol": symbol, "qty": qty}
        ).encode()
        + b"\n"
    )
    await w.drain()
    ack = json.loads(await r.readline())
    if ack["type"] == "reject":
        raise RuntimeError(f"{ack['code']}: {ack['message']}")
    fill = json.loads(await asyncio.wait_for(r.readline(), 10))
    w.close()
    return ack, fill


print(asyncio.run(buy("AAPL", 1, "demo-1")))
```

## Alert when the broker link is down

Cron every minute:

```bash
ibkr-mt5-bridge send '{"type":"status"}' | tail -1 | grep -q '"broker_connected": true' \
  || echo "IBKR link down" | mail -s "bridge alert" you@example.com
```

## Collect JSON logs with systemd

```toml
log_json = true
```
```bash
journalctl -u ibkr-mt5-bridge -o cat | jq 'select(.level=="WARNING" or .level=="ERROR")'
```
