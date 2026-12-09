# IBKR-to-MT5 Bridge documentation

Welcome. This documentation takes you from "never heard of it" to a monitored paper-trading
setup, and then to the details you need to run it responsibly.

## Where to start

| If you want to... | Read |
|---|---|
| Try it in 2 minutes without IBKR | [Getting started](getting-started.md), part 1 |
| Connect it to a real (paper) IBKR account | [Getting started](getting-started.md), part 2, then [IBKR setup](ibkr-setup.md) |
| Install the EA in MetaTrader 5 | [MT5 setup](mt5-setup.md) |
| Understand how it works | [Architecture](architecture.md) |
| Write your own client (not MT5) | [Protocol](protocol.md) |
| Look up a config key | [Configuration](configuration.md) |
| Fix a problem | [Troubleshooting](troubleshooting.md) |
| Run it 24/7 | [Deployment](deployment.md) and [Security](security.md) |
| Hack on it | [Development](development.md) and [Testing](testing.md) |

## The 60-second mental model

1. **MT5** executes trades on *its* broker (often a demo account). The **EA** listens to every
   deal that account makes.
2. For each deal the EA sends one JSON line to the **bridge** on `127.0.0.1:9000`.
3. The bridge **validates** it, **maps** the MT5 symbol to an IBKR contract, **converts** lots
   to units, runs **risk checks**, and places the order on **IBKR** through TWS / IB Gateway.
4. The bridge replies immediately with an `ack` (or a `reject` with a reason) and later pushes
   `event` messages (`Submitted`, `Filled`, ...).
5. Every order has an **id**. Sending the same id twice never trades twice.

So MT5 is the *signal source and chart/EA environment*; IBKR is the *execution venue*.

## Design principles

- **Fail closed.** Unknown symbol, bad message, risk breach, or disconnected broker means the
  order is rejected with a specific code, never silently dropped or guessed.
- **Local by default.** The bridge only listens on loopback unless you opt in and set a token.
- **Idempotent.** Network retries are normal; duplicate trades are not acceptable.
- **Boring technology.** asyncio, newline-delimited JSON, SQLite, TOML. Anything can speak it.
- **Honest about verification.** The README states which parts are tested and which are not.

## Conventions used in these docs

- `lots` are MT5 volume; `units` are what IBKR trades (shares, base-currency units, contracts).
- "Paper" means an IBKR paper-trading account; "sim" means the bridge's built-in simulated
  broker (no IBKR connection at all). They are different things.
- Code blocks tagged `toml` go in `config.toml`; `json` blocks are protocol messages.
