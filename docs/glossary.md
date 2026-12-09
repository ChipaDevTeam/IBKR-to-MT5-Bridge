# Glossary

| Term | Meaning |
|---|---|
| **Ack** | Bridge reply meaning "order accepted and submitted to the broker". Not a fill. |
| **Algo Trading** | MT5's master switch (toolbar button) allowing EAs to trade/connect. |
| **Base / quote currency** | In EURUSD, EUR is base, USD is quote. For `CASH` symbols `ib_symbol` = base, `currency` = quote. |
| **Bracket** | An entry order with attached take-profit and stop-loss children (OCA). |
| **CASH** | IBKR's security type for spot forex. |
| **Client id** | Integer identifying one API client of a TWS/Gateway instance. Must be unique. |
| **Deal** | MT5's record of an executed trade leg. Its type (BUY/SELL) is the executed direction. |
| **Dry run** | `dry_run = true`: connect to IBKR but never send orders. |
| **EA** | Expert Advisor, an MQL5 program running inside MT5. |
| **Event** | Asynchronous order status update pushed after an `ack`. |
| **FUT** | IBKR futures security type; needs an `expiry`. |
| **Hedging account** | MT5 account type allowing opposing positions in one symbol. |
| **IB Gateway** | Headless-friendly IBKR program exposing the API (alternative to TWS). |
| **Idempotency key** | The order `id`; resending it never creates a second order. |
| **IDEALPRO** | IBKR's forex routing venue. |
| **Kill switch** | Mechanism blocking new exposure (file or runtime message). |
| **Lot** | MT5 volume unit. Converted to broker **units** by `lot_size`. |
| **Magic number** | Integer tag an EA puts on its trades; used for `InpMagicFilter`. |
| **Netting account** | MT5 account type with one net position per symbol. |
| **OCA** | One-Cancels-All: children where filling one cancels the others. |
| **Paper account** | IBKR simulated-money account; separate login and ports. |
| **SMART** | IBKR's smart-routing pseudo-exchange for stocks. |
| **Sim mode** | The bridge's built-in simulated broker (`mode = "sim"`), no IBKR at all. |
| **STK / CFD** | IBKR security types for stocks/ETFs and contracts for difference. |
| **TIF** | Time in force: `DAY`, `GTC` (good till cancelled), `IOC` (immediate or cancel). |
| **TWS** | Trader Workstation, IBKR's desktop platform; also exposes the API. |
| **Unit** | What IBKR trades: shares, base-currency amount, or contracts. |
