# Roadmap and known limitations

v0.1.0 is an **alpha**: the architecture and the safety-critical logic are in place and tested
against a simulator, but real-world validation is the main outstanding work. Contributions on any
of this are very welcome.

## Known limitations (v0.1)

Ordered roughly by how much they can hurt you.

| # | Limitation | Impact | Workaround |
|---|---|---|---|
| 1 | **IBKR adapter only partly field-tested** (see [results](testing.md#field-test-results)) | Stocks filling, cancel, brackets, futures and reconnect are still unverified | Run the remaining [paper checklist](testing.md) items; report results |
| 2 | **EA not yet compiled/run in MetaTrader** | May need small syntax/behaviour fixes | Compile in MetaEditor; test on demo; report |
| 3 | **No replay or reconciliation of missed deals** | A deal made while the EA↔bridge link is down is never mirrored → positions drift | Compare `positions` with MT5 after any outage; fix manually |
| 4 | **Bracket children aren't cancelled when the position is closed** | Orphaned SL/TP orders at IBKR can open a position later | Keep `InpSendSLTP = false` (default) or cancel in TWS |
| 5 | **Rejects are stored under their id** (including transient ones like `NOT_CONNECTED`) | Re-sending the same id replays the old reject | Use a new id when deliberately resubmitting |
| 6 | **Market orders only from the EA**, no price/slippage guard | Fills at IBKR's price | Use size limits; trade liquid instruments |
| 7 | **No P&L/drawdown/notional/margin limits** | Risk layer is count/size based only | Use IBKR-side controls too |
| 8 | **Futures roll is manual** | Expired/near-expiry contract | Edit `expiry`, restart; see [symbol mapping](symbol-mapping.md) |
| 9 | **`CLOSE_ALL` on an unmapped future** uses a bare spec (no expiry/exchange) | IBKR may fail to resolve it | Close such positions in TWS or map the symbol |
| 9b | **No `cancel` message** | A resting limit/queued order can only be cancelled from TWS or by a client using the bridge's API client id | Cancel in TWS |
| 10 | **Fill feedback is log-only in MT5** | No terminal-side indication of IBKR state | Read the Experts log / `status` / `positions` |
| 11 | **Plain TCP, shared-secret auth** (no TLS) | Unsafe over untrusted networks | Keep it on loopback or tunnel it ([Security](security.md)) |
| 12 | **Single IBKR account per bridge** | | Run one bridge per account (different ports/client ids) |
| 13 | **Only developed/tested on Linux** | Windows/macOS may surface path/signal differences | Report issues |

## Planned

### Near term (toward v0.2)
- [ ] Field-validated IBKR adapter and EA; fix what real use uncovers; update the status table.
- [ ] **Startup/periodic reconciliation**: compare MT5 positions (sent by the EA) with IBKR and
      report or optionally correct drift.
- [ ] **Replay of missed deals** on EA reconnect (EA keeps a high-water mark of mirrored deals).
- [ ] **Bracket lifecycle**: cancel SL/TP children when the position is closed; optional
      "exits-only" mode.
- [ ] Don't persist **transient** rejects; only deterministic ones.
- [ ] Publish to PyPI and a container image to GHCR.
- [ ] Windows service wrapper docs verified on a real machine.

### Medium term
- [ ] Prometheus `/metrics` endpoint (order counts, rejects by code, latency, broker state).
- [ ] Price collars / max-slippage guard and optional market-hours check.
- [ ] Notional and margin-aware limits; daily loss limit using IBKR account data.
- [ ] Futures: automatic roll helpers and continuous-contract mapping.
- [ ] Commodity/metal (`CMDTY`) and index mappings, options.
- [ ] Optional TLS + mutual auth for remote setups.
- [ ] Reverse direction: reflect IBKR fills back into MT5 (e.g. a dashboard/indicator).
- [ ] Multi-account routing.

### Ideas, not committed
- Web UI for status and the kill switch.
- Strategy-level mirroring (per magic number → per IBKR sub-account).
- Additional brokers behind the same `Broker` protocol.

## How to help

- **Test on paper** and report results (a filled-in [checklist](testing.md) is gold).
- Pick an unchecked item above and open an issue to discuss before large changes.
- Improve the docs where you got stuck.

See [CONTRIBUTING.md](../CONTRIBUTING.md).
