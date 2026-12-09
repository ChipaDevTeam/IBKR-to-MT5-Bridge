# Contributing

Thanks for helping! This project handles real-money order flow, so we favour small, well-tested,
well-documented changes over big clever ones.

## Ways to contribute

- 🧪 **Field testing**: the single most valuable thing right now. Run the
  [paper-trading checklist](docs/testing.md) with a real IBKR paper account and MT5 demo and
  report what worked and what didn't.
- 🐛 **Bug reports**: use the bug template; include version, mode, sanitized config, and logs.
- 📖 **Docs**: if you got stuck, the docs are wrong; fix them.
- 💡 **Features**: open an issue first for anything beyond a small change, so we can agree on the
  design. See the [roadmap](docs/roadmap.md).
- 🔐 **Security issues**: do **not** open a public issue; see [SECURITY.md](SECURITY.md).

## Development setup

```bash
git clone https://github.com/<you>/IBKR-to-MT5-Bridge.git
cd IBKR-to-MT5-Bridge
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
make check          # ruff + mypy (strict) + pytest, same as CI
```

The [development guide](docs/development.md) covers layout, conventions and worked examples
(new risk check, message type, broker, instrument type).

## Pull request checklist

- [ ] One logical change per PR, with a clear description of **why**.
- [ ] `make check` passes (CI runs it on Linux, Windows, macOS and Python 3.11-3.13).
- [ ] New behaviour has tests; bug fixes have a **regression test** that fails without the fix.
- [ ] Anything user-visible is documented (`docs/`, `config.example.toml`, README status table).
- [ ] `CHANGELOG.md` has an entry under *Unreleased*.
- [ ] If you touched `ib_broker.py` or `mql5/IBKRBridge.mq5`, say which parts of the
      [paper checklist](docs/testing.md) you ran, and on which TWS/Gateway/MT5 versions. We can't
      verify those in CI, so your report is the evidence.
- [ ] No secrets, account numbers or personal data in code, tests, logs, or screenshots.

## Design rules we hold the line on

1. **Fail closed.** Ambiguity → reject with a specific `ErrorCode`, never guess.
2. **Validate at the edge** (`protocol.py`); the engine trusts parsed requests.
3. **Never double-trade.** Anything that retries must be idempotent.
4. **Safe defaults.** New options default to the safer behaviour; loopback-only, dry-run-friendly.
5. **No hidden state**: behaviour is explained in the docs and visible in logs.
6. **Be honest about verification.** Don't mark something "tested" in the docs unless it was.

## Commit and PR style

- Imperative, descriptive subject lines (`Reject orders below min_units`), body explaining motivation.
- Reference issues (`Fixes #123`).
- Keep unrelated formatting changes out of functional PRs (`ruff format` already enforces style).

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). Be kind and constructive.

## License

By contributing you agree that your contributions are licensed under the
[Apache License 2.0](LICENSE).
