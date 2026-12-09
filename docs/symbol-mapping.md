# Symbol mapping and lot sizes

MT5 symbol names and volumes don't match IBKR contracts. Every tradable symbol needs a mapping so
the bridge knows **what** to buy and **how many units** a lot means. Unmapped symbols are
rejected with `UNKNOWN_SYMBOL` (fail closed).

Inspect what the bridge will do **before** trading:

```bash
ibkr-mt5-bridge symbols -c config.toml            # everything configured
ibkr-mt5-bridge symbols -c config.toml EURUSD.m   # resolve one (suffixes applied)
```

## How resolution works

1. The MT5 symbol is upper-cased and trimmed.
2. A configured suffix from `strip_suffixes` is removed (`EURUSD.m` → `EURUSD`).
3. The result is looked up in `[symbols.map]` (case-insensitive).
4. If still unknown and `default_stock = true`, a US-stock spec on `SMART` is synthesised;
   otherwise → `UNKNOWN_SYMBOL`.

## Lots → units

`units = lots × lot_size`, then rounded **down** to a multiple of `unit_step`, and rejected if
below `min_units`. Rounding down is deliberate: the bridge never sends more than you asked
for. Tiny float noise is tolerated (`0.07 lots × 100000` is `7000`, not `6999`).

| Instrument | `lot_size` | Example |
|---|---|---|
| Stock / ETF | `1` | `10` lots → 10 shares; `2.9` → 2 shares; `0.4` → rejected |
| Forex | `100000` (default) | `0.1` lots → 10,000 base-currency units |
| Future | `1` | `2` lots → 2 contracts |

Always compare with what your MT5 broker calls a lot. Some brokers define stock CFD lots
differently (e.g. 1 lot = 100 shares); set `lot_size` accordingly.

## Recipes

### US stock / ETF
```toml
[symbols.map.AAPL]
sec_type = "STK"                # SMART routing, USD by default

[symbols.map.SPY]
primary_exchange = "ARCA"       # helps IBKR resolve ambiguous listings
```

### Non-US stock
```toml
[symbols.map.SAP]
ib_symbol = "SAP"
exchange = "SMART"
primary_exchange = "IBIS"
currency = "EUR"
```

### Forex
For `CASH`, `ib_symbol` is the **base** and `currency` the **quote**:

```toml
[symbols.map.EURUSD]
sec_type = "CASH"
ib_symbol = "EUR"
currency = "USD"                # lot_size defaults to 100000, exchange to IDEALPRO

[symbols.map.USDJPY]
sec_type = "CASH"
ib_symbol = "USD"
currency = "JPY"

[symbols.map.GBPUSD]
sec_type = "CASH"
ib_symbol = "GBP"
currency = "USD"
min_units = 25000               # match IBKR's minimum for this pair
unit_step = 1000
```

Forex also depends on your account's cash currencies: IBKR may refuse (Error 201, *currency leverage*) a trade or close that would leave a currency balance negative. See [Troubleshooting](troubleshooting.md#4-ibkr-rejects-or-doesnt-fill).

IBKR enforces forex minimum order sizes; if `min_units` is too low the order reaches IBKR and is
rejected there (`Rejected` event). Prefer to catch it in the mapping.

### Futures
```toml
[symbols.map.ES]
sec_type = "FUT"
exchange = "CME"
expiry = "202612"               # YYYYMM (required)
multiplier = "50"
```

**Rolling is manual in v0.1.** When the contract nears expiry, edit `expiry` and restart. Close
positions in the expiring contract first. Automatic rolling is on the [roadmap](roadmap.md).

### CFDs
```toml
[symbols.map.XYZ]
sec_type = "CFD"
exchange = "SMART"
currency = "USD"
```
CFD availability depends on your jurisdiction and IBKR account permissions.

### Broker suffixes
```toml
[symbols]
strip_suffixes = [".m", "-ECN", ".US"]
```

## Not supported yet

- **Spot metals / commodities** (`CMDTY`, e.g. `XAUUSD`): use the corresponding future (e.g. gold
  futures) with an explicit `expiry` instead.
- **Options, bonds, warrants, crypto.**
- **Automatic futures roll / continuous contracts.**
- **Index CFDs without an explicit mapping.** MT5 index CFD names (`US500`, `GER40`...) have no
  universal IBKR equivalent; map them to a future or ETF *you* choose and size `lot_size`
  carefully.

## Position reporting

`positions` reports in MT5 terms where possible: the bridge reverse-maps `(ib_symbol,
sec_type)` to the MT5 name and converts units back to lots. Positions with no mapping are
reported under the IBKR symbol, with `lots = units`.

## Validation done on load

`sec_type` must be one of `STK`, `CASH`, `FUT`, `CFD`; `FUT` requires `expiry`;
`lot_size`, `min_units`, and `unit_step` must be positive. A bad entry stops startup with a
message naming the symbol.
