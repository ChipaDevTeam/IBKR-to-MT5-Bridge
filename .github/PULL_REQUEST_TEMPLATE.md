## What and why

<!-- What does this change, and why is it needed? Link issues: Fixes #123 -->

## How it was tested

- [ ] `make check` passes (ruff, mypy --strict, pytest)
- [ ] New/changed behaviour has tests (bug fixes: a regression test that fails without the fix)
- [ ] Touches `ib_broker.py` or the EA? Paper-checklist sections run (versions of TWS/Gateway/MT5):

## Safety review

- [ ] Fails closed on bad/ambiguous input
- [ ] Can't cause duplicate or oversized orders (idempotency/risk checks intact)
- [ ] Safe default for any new option

## Docs

- [ ] Docs / `config.example.toml` / README status table updated
- [ ] `CHANGELOG.md` entry under *Unreleased*
- [ ] No secrets, account numbers or personal data included
