# survivorMoney — Fund Floor

A six-role research desk based on [Roan’s nine-page blueprint](https://x.com/RohOnChain/status/2129215678280593735), implemented as an auditable Python service. It researches hypotheses, evaluates fixed strategy templates, rejects weak evidence, sizes survivors, and supports paper execution. **It has no live-trading path. No strategy is certified profitable.**

## Quick start

Python 3.11+; no runtime dependencies.

```sh
python -m unittest discover -s tests -v
python -m desk.cli cycle
python -m desk.cli status
python -m desk.cli run --host 0.0.0.0 --port 3000
```

The worker serves a read-only dashboard at port 3000 and writes a SQLite journal to `state/desk.sqlite`. `/healthz` returns 503 if the worker heartbeat is absent or stale. `serve` runs only the dashboard; it does not run the desk. The default `cycle` rejects missing inputs rather than creating results. Paper execution is paused in `mandate.json`.

Try `python -m desk.cli demo` and `python -m desk.cli backtest DEMO momentum` to verify that synthetic data is rejected. Use a separate `--state` and `--data` directory for experiments; don't mix demo and production journals.

## What is implemented

- Six explicit roles: Chief of Staff, Scout, Analyst, Quant, Skeptic, Risk Officer; ownership and handoffs persist in SQLite.
- Optional xAI web/X research and Alpaca news. Research is stored as unreviewed evidence; it cannot run arbitrary Python or approve orders.
- Three bounded templates: momentum, breakout, mean reversion. Each has at most three parameters. Every attempted experiment, including failures, counts toward selection correction.
- Rolling 70/30 evaluation with disjoint test periods, next-open fills, mark-to-market returns, gap-aware stops, and costs on both sides.
- Gates: five years including 2020 and 2022; OOS Sharpe ≥1, deflated Sharpe probability ≥0.95, t-stat ≥3, drawdown ≤20%, ≥100 completed OOS trades; verified data provenance.
- Volatility sizing and regime multipliers; 1% risk per trade, 3% daily stop, 10% account drawdown halt, five positions, no leverage.
- Local paper ledger and an Alpaca paper-only bracket-order adapter, submission journaling, broker reconciliation, stale quote checks, duplicate protection, and a persistent kill switch.
- New York schedule, restart-safe job records, read-only monitoring, Docker and systemd deployment files, GitHub CI.

## Connect real data and paper trading

1. Add `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` through your environment’s secret manager. Use a **dedicated paper account** with no positions/orders and its starting equity set to the mandate’s capital ($10,000 by default). No credentials belong in Git or chat.
2. Fetch data: `python -m desk.cli fetch SPY`. Repeat for the watchlist. This retrieves adjusted IEX daily data, **not a verified historical investable universe**. Its manifest is intentionally unqualified.
3. Supply verified daily CSV files plus provenance manifests. See [data requirements](docs/DATA.md). Current-symbol histories and a checked box do not fix survivorship bias. IEX covers one exchange; volume signals differ from consolidated SIP data.
4. Run `cycle`, inspect trial evidence and failing gates, and review the morning brief. Do not weaken gates to force survivors. `backtest SYMBOL STRATEGY --params '{...}'` registers every custom parameter attempt.
5. For actual paper orders, review `mandate.json`, set `broker` to `alpaca_paper` and `paper_enabled` to `true`, then restart the worker. Default `local` uses a simulated ledger with fresh Alpaca quotes; it never submits broker orders.
6. Keep paper records for at least 30 days and independently compare realized Sharpe, costs, fills and drawdown with OOS expectations. There is **no automatic or manual live promotion command** in this version.

Optional research: set `XAI_API_KEY` and `XAI_MODEL` to a model supported by your account with web/X tools. The provider adapter is opt-in and has not been validated against a funded account. Without it, price-based template cards still run; the application does not claim to monitor X.

## Operate

```sh
python -m desk.cli brief
python -m desk.cli reconcile
# Stop the worker first for commands that change state:
python -m desk.cli halt 'operator stop' --flatten
python -m desk.cli resume --acknowledge
```

Only one process can mutate a journal at a time. Pause the worker before a one-off mutation; a separate `status` reader is allowed. A changed mandate halts the worker until reviewed and restarted. Halting without `--flatten` pauses entries; it leaves positions and protective broker orders in place. Flattening sends cancellation/closure requests in Alpaca paper mode; a failure is logged and requires broker review. Local flattening uses last marks and is explicitly labeled a simulation.

See [strategy assumptions](docs/STRATEGY.md), [operations and continuous hosting](docs/OPERATIONS.md), and [implementation coverage](docs/COVERAGE.md).
