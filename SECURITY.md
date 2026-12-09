# Security policy

This software can place real orders. We take security reports seriously.

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Use GitHub's private reporting: on the repository page go to *Security → Report a vulnerability*
([direct link](https://github.com/ChipaDevTeam/IBKR-to-MT5-Bridge/security/advisories/new)).
Include: affected version, a description and impact, and steps or a proof of concept. Please
don't include real account numbers, tokens, or credentials.

We aim to acknowledge reports within a few days and to coordinate a fix and disclosure with you.
This is a volunteer-run project, so these are goals, not guarantees.

## Scope

In scope: the bridge (`src/`), the EA (`mql5/`), the default configuration, the Docker image and
systemd unit, and the documentation where it gives unsafe advice. Examples of things we care about:
authentication bypass, a way to make the bridge bind or trade beyond its configured limits, input
that crashes the server or bypasses validation, secret leakage in logs, duplicate/unintended order
placement.

Out of scope: vulnerabilities in TWS / IB Gateway, `ib_async`, MetaTrader, or your OS (report
those upstream); attacks requiring prior control of the host; issues that need you to disable the
documented safeguards.

## Supported versions

Only the latest release receives fixes while the project is in alpha.

## Hardening guidance

See [docs/security.md](docs/security.md) for the threat model and deployment checklist.
