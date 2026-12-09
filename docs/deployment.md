# Deployment

How to run the bridge unattended. Read [Security](security.md) alongside this page.

Whatever the platform, the pieces are the same:

1. **TWS or IB Gateway**, logged in, API enabled ([IBKR setup](ibkr-setup.md)).
2. **The bridge**, started automatically and restarted on failure.
3. **MT5** with the EA attached.

Keep all three on the **same machine** if you can; that keeps every socket on loopback.

## Install

```bash
python -m venv /opt/ibkr-mt5-bridge/venv
/opt/ibkr-mt5-bridge/venv/bin/pip install /path/to/IBKR-to-MT5-Bridge   # or: pip install -e . for dev
```

Create a config at `/etc/ibkr-mt5-bridge/config.toml`
(see [Configuration](configuration.md)) and a data dir for the state DB:

```bash
sudo useradd --system --home /var/lib/ibkr-mt5-bridge --shell /usr/sbin/nologin ibkr-bridge
sudo install -d -o ibkr-bridge -g ibkr-bridge /var/lib/ibkr-mt5-bridge
```

Always set `state_db = "/var/lib/ibkr-mt5-bridge/state.db"` so duplicate protection survives
restarts.

## Linux: systemd

[`deploy/ibkr-mt5-bridge.service`](../deploy/ibkr-mt5-bridge.service) is a hardened unit:

```bash
sudo cp deploy/ibkr-mt5-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ibkr-mt5-bridge
journalctl -u ibkr-mt5-bridge -f
```

Secrets go in an environment file readable only by root, not in the unit:

```bash
sudo install -m 600 /dev/null /etc/ibkr-mt5-bridge/env
echo 'IBKR_BRIDGE_AUTH_TOKEN=change-me-to-a-long-random-string' | sudo tee -a /etc/ibkr-mt5-bridge/env
```

Useful commands:

```bash
sudo systemctl restart ibkr-mt5-bridge
sudo -u ibkr-bridge touch /var/lib/ibkr-mt5-bridge/STOP     # engage the kill switch
```

## Docker

The image runs the bridge only; TWS/Gateway and MT5 run on the host (or elsewhere).

```bash
docker build -t ibkr-mt5-bridge .
docker run -d --name ibkr-bridge --restart unless-stopped \
  -p 127.0.0.1:9000:9000 \
  -e IBKR_BRIDGE_MODE=ibkr \
  -e IBKR_BRIDGE_DRY_RUN=true \
  -e IBKR_HOST=host.docker.internal \
  -e IBKR_PORT=7497 \
  -e IBKR_BRIDGE_AUTH_TOKEN="$(openssl rand -hex 24)" \
  -v "$PWD/config.toml:/etc/ibkr-mt5-bridge/config.toml:ro" \
  -v ibkr-bridge-data:/data \
  --add-host host.docker.internal:host-gateway \
  ibkr-mt5-bridge
```

Notes:

- Inside the container the bridge must bind `0.0.0.0` so Docker can forward to it. The image sets
  that together with `IBKR_BRIDGE_ALLOW_REMOTE=1`, which is why a **token is mandatory**
  (≥16 chars). Publish the port on `127.0.0.1` only (`-p 127.0.0.1:9000:9000`), as above.
- TWS/Gateway rejects connections from other hosts unless you disable *Allow connections from
  localhost only* or add the Docker bridge IP to *Trusted IPs*. That widens exposure; make sure
  the API port is firewalled from everything except the Docker network. Running the bridge
  natively avoids this trade-off.
- A `docker-compose.yml` is provided for the same setup.

## Windows

Run MT5, TWS/Gateway and the bridge on the same Windows host:

```powershell
py -3.12 -m venv C:\ibkr-bridge\venv
C:\ibkr-bridge\venv\Scripts\pip install C:\path\to\IBKR-to-MT5-Bridge
C:\ibkr-bridge\venv\Scripts\ibkr-mt5-bridge run -c C:\ibkr-bridge\config.toml
```

To keep it running across reboots use the Task Scheduler ("Run whether user is logged on or
not", restart on failure) or a service wrapper such as NSSM. Store the token in a machine-level
environment variable. On Windows, Ctrl+C is the clean way to stop a console run.

## macOS

Same as Linux for the Python parts; use a `launchd` plist to keep it alive. MT5 on macOS runs
through MetaQuotes' Wine-based app, with the same socket notes as in [MT5 setup](mt5-setup.md).

## Keeping TWS / Gateway alive

The bridge reconnects by itself, but the **IBKR software must be running and logged in**. Plan for
its daily restart/logoff and 2FA; see [IBKR setup §7](ibkr-setup.md#7-daily-restarts-logins-and-2fa).

## Monitoring

- **Liveness/readiness**: `ibkr-mt5-bridge send '{"type":"status"}'` returns JSON including
  `broker_connected` and `kill_switch`. Use it from a cron/health-check; non-zero exit or
  `broker_connected:false` for several minutes is worth alerting on.
- **Logs**: set `log_json = true` and ship to your aggregator. Useful lines: `order id=...`,
  `event ...`, `IBKR connection lost`, `reconnect failed`.
- **Reconciliation**: schedule a periodic comparison of `positions` against MT5. There is no
  built-in reconciler yet ([roadmap](roadmap.md)).

## Upgrades

1. Engage the kill switch (or stop the EA).
2. `pip install -U` / pull, check the [changelog](../CHANGELOG.md) for config or protocol changes.
3. `ibkr-mt5-bridge check-config -c config.toml`.
4. Restart. Re-run a dry-run order before re-enabling trading.

## Backups and state

The only state is the SQLite file at `state_db` (order ids and their responses). It's safe to
back up while running; losing it only loses duplicate-protection history.
