# Security

This software can place real orders with real money. Treat it like any other trading
infrastructure: minimise what can reach it, and assume mistakes will happen.

To report a vulnerability privately, see [SECURITY.md](../SECURITY.md).

## Threat model

The bridge protects against:

- **Accidental exposure**: it refuses non-loopback binding without an explicit opt-in and a
  strong token.
- **Malformed or hostile input** from a connected client: strict validation of every field,
  64 KiB line limit, client limit, no `eval`/shell/file access from message content.
- **Runaway automation / fat fingers**: the [risk layer](risk-management.md).
- **Replays and retries**: idempotency keys.

It does **not** protect against:

- Anyone who can already **log into your machine** or read your process memory/config.
- Anyone who can reach **TWS/Gateway's API port**, which has its own (weak) trust model: the
  API accepts any local client that is allowed by its *Trusted IPs* setting.
- **Eavesdropping or tampering on a network path**: the protocol is plain TCP with a shared-secret
  token; there is **no TLS**.
- A **compromised MT5 terminal or EA**: whatever it sends will be validated and risk-checked, but
  within your limits it will be executed.

## Hardening checklist

- [ ] Run bridge, TWS/Gateway and MT5 on **one host**; keep `server.host = "127.0.0.1"`.
- [ ] Keep TWS/Gateway on **localhost only** (*Allow connections from localhost only*) with
      `127.0.0.1` as the only trusted IP.
- [ ] Set an `auth_token` anyway (≥16 random chars). It stops other local users/processes from
      trading through the bridge. Generate with `openssl rand -hex 24`.
- [ ] Keep the token **out of git**: use `IBKR_BRIDGE_AUTH_TOKEN` or a root-only env file;
      `config.toml` is git-ignored.
- [ ] Run as an **unprivileged user** (the provided systemd unit sandboxes the service).
- [ ] Use a file `state_db` and a `kill_switch_file`, and know how to touch it quickly.
- [ ] Set conservative [risk limits](risk-management.md) and an `allowed_symbols` list.
- [ ] Use a **dedicated IBKR user** with only the permissions you need where possible, and enable
      IBKR's own 2FA and account alerts.
- [ ] Don't expose any of these ports to the internet: bridge `9000`, TWS/Gateway
      `7496/7497/4001/4002`.

## Remote setups

If the EA must reach the bridge across machines, prefer an encrypted transport you control:

```bash
# On the MT5 machine: forward local 9000 to the bridge host. The EA keeps using 127.0.0.1.
ssh -N -L 9000:127.0.0.1:9000 user@bridge-host
```

or a VPN such as WireGuard. Only as a last resort bind the bridge to a LAN address with
`allow_remote = true`, a long token, and a firewall rule limited to the MT5 machine's IP. The
token is sent in clear text on that path.

## Secrets handling

| Secret | Where it lives | Notes |
|---|---|---|
| Bridge `auth_token` | env var or root-only file; also the EA's `InpToken` | The EA input is visible in the terminal's chart/EA settings and in MT5 profile files. Treat the machine as trusted. |
| IBKR credentials | Never touch this project | You log in to TWS/Gateway yourself (or via a tool like IBC). The bridge never sees your password. |

The bridge **never logs** the token. Order ids, symbols, quantities and prices are logged. Don't
ship logs to untrusted places.

## Supply chain

The only runtime dependency is [`ib_async`](https://github.com/ib-api-reloaded/ib_async). Pin
versions in production (`pip install ib_async==<tested version>`) and review upgrades. Releases of
this project should be installed from a tagged source you trust.

## Dry-run and read-only modes as safety tools

- `dry_run = true`: full pipeline, **no orders sent**. Use after any upgrade/config change.
- `[ib] readonly = true`, or IBKR's *Read-Only API* setting: IBKR itself refuses orders. A good
  default for monitoring-only deployments.
