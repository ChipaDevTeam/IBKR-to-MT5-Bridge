from pathlib import Path

import pytest

from ibkr_mt5_bridge.config import ConfigError, from_dict, load

ROOT = Path(__file__).resolve().parent.parent


def test_defaults_are_safe():
    cfg = from_dict({}, env={})
    assert cfg.mode == "sim" and cfg.server.host == "127.0.0.1" and not cfg.dry_run


def test_example_config_is_valid():
    cfg = load(ROOT / "config.example.toml", env={})
    assert {s.mt5 for s in cfg.symbols.all()} >= {"AAPL", "EURUSD", "ES"}


def test_unknown_keys_rejected():
    with pytest.raises(ConfigError, match="unknown key"):
        from_dict({"server": {"prot": 1}}, env={})
    with pytest.raises(ConfigError, match="unknown key"):
        from_dict({"modee": "sim"}, env={})


def test_remote_bind_needs_opt_in_and_token():
    with pytest.raises(ConfigError, match="not loopback"):
        from_dict({"server": {"host": "0.0.0.0"}}, env={})
    with pytest.raises(ConfigError, match="auth_token"):
        from_dict({"server": {"host": "0.0.0.0", "allow_remote": True}}, env={})
    cfg = from_dict(
        {"server": {"host": "0.0.0.0", "allow_remote": True, "auth_token": "x" * 16}}, env={}
    )
    assert cfg.server.host == "0.0.0.0"


def test_bad_mode_and_port():
    with pytest.raises(ConfigError):
        from_dict({"mode": "live"}, env={})
    with pytest.raises(ConfigError):
        from_dict({"server": {"port": 0}}, env={})


def test_env_overrides():
    cfg = from_dict(
        {},
        env={
            "IBKR_BRIDGE_PORT": "9100",
            "IBKR_PORT": "4002",
            "IBKR_BRIDGE_DRY_RUN": "true",
            "IBKR_BRIDGE_MODE": "ibkr",
            "IBKR_ACCOUNT": "DU1",
        },
    )
    assert (cfg.server.port, cfg.ib.port, cfg.dry_run, cfg.mode, cfg.ib.account) == (
        9100,
        4002,
        True,
        "ibkr",
        "DU1",
    )


def test_env_can_enable_remote_bind_for_containers():
    cfg = from_dict(
        {},
        env={
            "IBKR_BRIDGE_HOST": "0.0.0.0",
            "IBKR_BRIDGE_ALLOW_REMOTE": "1",
            "IBKR_BRIDGE_AUTH_TOKEN": "t" * 20,
            "IBKR_BRIDGE_STATE_DB": "/data/state.db",
        },
    )
    assert cfg.server.host == "0.0.0.0" and cfg.state_db == "/data/state.db"
    with pytest.raises(ConfigError):  # still refuses without a token
        from_dict({}, env={"IBKR_BRIDGE_HOST": "0.0.0.0", "IBKR_BRIDGE_ALLOW_REMOTE": "1"})


def test_missing_and_malformed_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load(tmp_path / "nope.toml", env={})
    bad = tmp_path / "bad.toml"
    bad.write_text("mode = ")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load(bad, env={})
