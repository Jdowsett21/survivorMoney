# Statistical and execution assumptions

The source is a research operating model, not a specific alpha. This project does not repeat the post's earnings claims. Three initial long-only templates give the Quant bounded hypotheses to falsify:

- Momentum: positive lookback return and close above its trend average.
- Breakout: close above the preceding lookback high and trend average.
- Mean reversion: rolling price z-score below a negative threshold.

The economic stories are trend persistence and temporary price pressure. They are hypotheses, not established benefits for this watchlist. Shorting, crypto perps, funding data, earnings/calendar event filters and TradingView automation are not implemented in this nine-page version.

## Skeptic

Signals see only prior completed bars; entries fill at the next open. Each rolling window contains 756 sessions by default, 70% training/context and 30% testing. Advance by the length of the test section, so OOS bars never overlap. Training is context only: parameters are preregistered, not optimized. The final test window may be shorter, but requires at least 20 sessions. Positions close at each fold's final open and the next fold starts flat. This adds turnover relative to a continuous position and must be considered when comparing paper results.

Both entry and exit charge the configured fee and slippage basis points. Stop gaps fill at the worse opening price. Equity includes unrealized daily P&L. The backtest is a simplified daily-bar simulator: it cannot model intraday liquidity, borrow, impact, outages or partial fills. Backtests use a 2R target, a stop, signal reversal, and a fold-boundary exit. When a daily bar touches both stop and target, the stop wins. Gap targets may fill at the better opening price. Paper brackets use the same stop and target; broker orders do not yet implement signal-reversal exits or the artificial fold-boundary exit, so independent paper comparison remains essential.

Sharpe uses arithmetic daily mean / sample standard deviation, annualized by sqrt(252). The t-stat is the unannualized ratio times sqrt(number of OOS sessions); it assumes independent returns and is not HAC-adjusted. Serial dependence can inflate it. The DSR implementation uses skewness, kurtosis and the expected maximum Sharpe under all logged trials, in daily units; the dispersion floor is 1/sqrt(n-1). Trial records include failed experiments with zero estimated Sharpe. This is an engineering approximation to a research diagnostic, not a substitute for an independent statistical review. Correlated trials and nonstationarity remain limitations. No claims of peer-reviewed implementation accuracy are made.

Every later attempt causes earlier DSR values to be recomputed using the entire journal's trial count. Do not reset/delete the journal to improve significance. Repeated daily runs also count; this may become highly conservative. A production research program should preregister data snapshots and independently audit this policy.

## Risk and execution

Annual realized 20-session volatility determines a target weight, capped at 20%. Regimes scale weight by 1, 0.7, 0.4, or zero. Share count is bounded by the entry-to-stop dollar distance and available cash. This nominal 1% stop risk excludes gap risk and transaction costs: realized loss can exceed it. Neither stops nor polling guarantee a maximum loss.

The execution plan uses the latest completed daily close and ATR stop; a current ask must be within 0.5%, valid, sourced, and no older than 120 seconds. Local simulation never fills a buy above its limit and samples exits at polling time, so it is less realistic than Alpaca paper. Alpaca gets a limit bracket, with attached stop and target. Fill slippage over 0.5% halts and requests flattening. Ambiguous submissions halt instead of blindly retrying.

The real-broker account is paper-only, dedicated, initially empty, and must match mandate capital within 1%. Monitoring uses broker equity, including unrealized P&L. Pending entries reserve capacity. Daily-stop baselines use the broker's prior equity and local simulation's last mark. Local session checks do not include an exchange holiday calendar; Alpaca execution checks its clock. A daily stop requires operator acknowledgment after the next session; drawdown halt cannot resume while the threshold is still breached.

## References

- [Source blueprint](https://x.com/RohOnChain/status/2129215678280593735)
- [Deflated Sharpe Ratio — Bailey and López de Prado](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551)
- [Probability of Backtest Overfitting — Bailey et al.](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253)
- [Alpaca order documentation](https://docs.alpaca.markets/us/docs/working-with-orders)
- [Alpaca historical data feeds](https://docs.alpaca.markets/us/docs/historical-stock-data-1)
