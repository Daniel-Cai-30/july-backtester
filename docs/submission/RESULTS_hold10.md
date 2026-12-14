# Results of the TEN-session strategy only (from the saved run reports; nothing was re-optimised)

Every figure below is for the ten-holding-session version (`ETF Dip time-only hold10 (BIL funded)`). Each row is its own continuous $100,000 account. Normal costs: 5 bps per side on QQQ/IWM/DIA, 2 bps on BIL; gfv_aware settlement.

| Period | Net CAGR | BIL CAGR | Excess over BIL | Max drawdown | SPY max drawdown | Sharpe (excess of BIL) | Closed trades | Avg hold (sessions) | Avg risk exposure | Total costs | Final NAV |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2008-01-02 to 2015-12-31 (development) | +4.63% | +0.17% | +4.46 pp | -25.81% | -52.42% | 0.47 | 104 | 10.00 | 26.1% | $7,614 | $143,623 |
| 2015-01-02 to 2022-12-30 | +7.69% | +0.77% | +6.92 pp | -16.30% | -33.72% | 0.74 | 105 | 10.00 | 26.2% | $9,061 | $180,774 |
| 2023-01-03 to 2025-12-31 (later-period research) | +8.88% | +4.78% | +4.10 pp | -9.05% | -18.76% | 0.52 | 43 | 10.00 | 28.6% | $3,117 | $128,884 |
| 2023-01-03 to 2025-12-31, doubled costs (10 bps ETFs / 4 bps BIL) | +7.84% | +4.77% | +3.07 pp | -9.24% | -18.76% | 0.40 | 43 | 10.00 | 28.6% | $6,142 | $125,266 |

Sharpe = mean of daily (strategy return - BIL return) divided by its sample standard deviation (ddof 1), times sqrt(252). CAGR = (ending NAV / starting NAV)^(252 / sessions) - 1.
Positions still open at the end of 2008-2015 and 2015-2022 are marked at the final close and are not counted among closed trades; in 2023-2025 the last sale (2025-12-31 open) settles on 2026-01-02 and is carried at face value. No later prices are used to finish trades.

## Honest limitations

- Ten sessions was chosen AFTER reviewing results from 2008-2015 and 2015-2022 (it ranked 2nd of five holds, then 1st). The choice is not independent of those periods, and 2023-2025 had already been seen for the five-session version.
- In 2023-2025 the ten-session version did not beat the original five-session version in a measurable way (+0.16 pp excess CAGR, 90% interval -4.8 to +5.1 pp), and its maximum drawdown was slightly deeper.
- Results come from one historical path of overlapping trades, using Yahoo total-return prices and assumed all-in costs; this is research code, not investment advice or a live-trading system.
- All figures are from simulated, hypothetical accounts. The ten-session version's deepest drawdown in the development period (2008-2015) was -25.8%.
