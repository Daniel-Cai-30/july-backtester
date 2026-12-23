# ETF dip mean reversion: selected H=7 / -3% / 3-session version (one page)

**Rules.** Universe QQQ, IWM, DIA. At each close, an ETF qualifies if its 3-session return is **<= -3%**; the lowest dip score (3-session return / (20-session volatility x sqrt 3)) wins, ties to the alphabetically earlier ticker. Buy **50% of equity at the next open**, one position, fixed shares, no resizing. The entry session is holding day one; the **7th holding close** generates the exit, sold at the **next permitted open** (pending until fully sold). No stops, targets, trend filters or models. Idle cash is in SHY until the open of **2007-06-27**, then BIL (real sales and purchases). Costs 5 bps per side on the ETFs, 2 bps on SHY/BIL; Reg T cash-account settlement (T+2, T+1 from 2024-05-28). Yahoo total-return prices (no income counted twice); the cash benchmark follows the identical SHY/BIL policy.

**Why it might work.** After a sharp 3-day fall in a liquid index ETF, prices may rebound over days (liquidity and overreaction effects); a time exit needs no predicted target; idle capital earns the cash yield.

**Selection and test.** (H, threshold, lookback) = (7, -3%, 3) was selected from 60 settings by net Sharpe vs cash on **2005-2014 only** (record: `SELECTION_RECORD_2026-12-23.md`), then fixed and run on 2015-2025.

| 2015-2025 (main), $100k, after costs | Selected H7 / -3% | Fixed H5 / -2% |
|---|---|---|
| Net CAGR / cash CAGR | 7.42% / 1.84% | 5.55% / 1.84% |
| Excess CAGR (>= 1 pp? >= 2 pp?) | **+5.57 pp** (yes, yes) | +3.70 pp (yes, yes) |
| Max drawdown / SPY | -15.99% / -33.72% (smaller) | -14.60% / -33.72% (smaller) |
| Sharpe vs cash, trades, costs | 0.71, 112, $10,959 | 0.48, 205, $17,051 |

**Full period 2005-2025** (includes the selection window; not out-of-sample; the 20-year evidence): selected 7.68% vs cash 1.49% (**+6.18 pp**), max drawdown -15.99% vs SPY -55.19%; fixed H5 4.80% (+3.31 pp), -16.44%. **Zach's standards (excess CAGR 1-2 pp, drawdown smaller than SPY) are met by both versions in both periods**, on unrounded values.

**Comparison.** The selected version differs from the baseline in **both** the threshold (-3% vs -2%) and the hold (7 vs 5), so the gap does not isolate the holding period.

**Tried, did not work.** A machine-learning confidence sizing model; moving-average exits; a ten-session version (indistinguishable from five in 2023-2025); a frozen-protocol H=3 pick that cleared 2 pp by only 0.012 pp; an adaptive walk-forward over all settings (no better than a typical fixed one).

**Where it can fail.** It is invested about 14% of the time, so it **lags SPY badly in rallies** (2015-2025: 7.42% vs 13.40% a year) and earned less than cash in 2015, 2018 and 2025. Dips that keep falling (2008-style) hurt longer holds. Under the stricter `settled_only` model (no use of unsettled proceeds) the selected CAGR is 6.00% (2015-2025) and the baseline's full-period excess falls to +1.41 pp.

**Limitations.** Costs are assumptions, not broker fees. SHY (1-3 year Treasuries) is a **proxy with interest-rate risk**, not literal cash, for 2005-2007. Settlement uses a conservative bank-holiday approximation. 112 trades in 2015-2025 is a modest sample. **2015-2025 is not a blind holdout:** its results and alternative settings were inspected during earlier research, and the grid was widened after earlier later-period results were known; the selection itself read no price after 2014. Yahoo revisions can change last digits. Hypothetical simulated results, not investment advice.
