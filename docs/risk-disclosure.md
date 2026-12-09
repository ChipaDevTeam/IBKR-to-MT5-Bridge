# Risk disclosure and disclaimer

**Please read this before connecting the software to any account holding real money.**

## Not financial advice

This project is open-source infrastructure code. It does not provide investment advice,
recommendations, signals or strategies, and nothing in this repository (code, docs, examples,
default values) should be read as such. Example symbols and sizes are illustrations only.

## Trading risk

Trading securities, forex, futures and derivatives involves substantial risk of loss, including
the loss of more than your initial deposit in some products. Automated trading can lose money
faster than manual trading, and errors can be repeated at machine speed.

## Software risk

This software is **alpha quality**. Specifically:

- The IBKR adapter and the MT5 Expert Advisor **have not yet been validated against live
  software** by the maintainers (see the README status table and [roadmap](roadmap.md)).
- It can contain bugs that place unintended orders, wrong sizes, duplicate orders, or fail to
  place or close orders.
- It does not currently reconcile positions between MT5 and IBKR; they can drift.
- Its risk limits are guard rails, not guarantees; they do not limit losses by currency amount.
- Network, platform (MT5, TWS, Gateway), broker, exchange and data problems can all cause missed
  or incorrect trades.

## Your responsibilities

- Test thoroughly on **paper/demo** accounts first ([checklist](testing.md)).
- Start live with the smallest sizes and tightest [limits](risk-management.md).
- Monitor the system, and know how to flatten positions manually in TWS. Keep the kill switch
  within reach.
- Comply with your broker's terms (including their API and automated-trading rules), your local
  laws, and tax obligations. Product availability and permissions vary by jurisdiction.
- Secure your machine, credentials and API ports ([Security](security.md)).

## No warranty, no liability

The software is licensed under the [Apache License 2.0](../LICENSE), which provides it **"AS IS"
without warranties of any kind** and limits liability. The authors and contributors are not
responsible for any trading losses or other damages arising from the use of this software.

## Trademarks and affiliation

This project is independent. It is **not affiliated with, endorsed by, or sponsored by**
Interactive Brokers LLC (or its affiliates) or MetaQuotes Ltd. "Interactive Brokers", "IBKR",
"TWS", "MetaTrader", and "MT5" are trademarks of their respective owners and are used here only to
describe compatibility.
