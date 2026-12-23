# ETF dip mean reversion — long-window revision (one page; draft, unpublished)

**Idea.** When QQQ, IWM or DIA closes down 2% or more over three sessions, buy the most oversold one (three-day return divided by 20-day volatility x sqrt 3), put 50% of the account in it at the next open, hold it untouched for a fixed number of sessions H, sell at the following open, and keep the rest in cash instruments. One position at a time, no stops, targets, moving averages or models. Costs 5 bps per side on the ETFs, 2 bps on the cash ETFs; settlement modelled as a Reg T cash account (T+2, T+1 from 2024-05-28; unsettled proceeds can fund a purchase but those shares are locked until they settle).

**Selection method.** Zach asked for H to be chosen on an earlier window and judged later. H in {2,3,5,10,20} was ranked on 2005-2014 only by net Sharpe versus the cash benchmark (ties -> shorter H), under a protocol saved and checksummed before any result existed. The selection inputs contained no price after 2014-12-31. The pick was H = 3 (Sharpe 0.68 vs 0.37-0.40 for 5/10/20). 2015-2025 was then run with H=3 and with a fixed H=5 as comparator. 2015-2025 is chronological out-of-sample under this procedure, **not** a clean holdout: earlier project work had already examined 2008-2025 with five- and ten-session versions.

**Cash proxy.** BIL began in May 2007. Idle cash sits in SHY until 2007-06-27 (the 21st BIL session; fixed by availability) and in BIL afterwards, switched with real sales/purchases, costs and settlement (a small tested engine extension). SHY is a 1-3 year Treasury fund with extra interest-rate risk; the cash benchmark follows the identical SHY/BIL policy and is labelled so.

**Results (net of costs, continuous $100,000).**
| | CAGR | Cash CAGR | Excess | Max DD | SPY Max DD |
|---|---|---|---|---|---|
| Selection 2005-14, H=3 | 6.39% | 1.11% | +5.28 pp | -16.5% | -55.2% |
| Later 2015-25, H=3 (selected) | 3.86% | 1.84% | +2.01 pp | -15.1% | -33.7% |
| Later 2015-25, H=5 (fixed) | 5.55% | 1.84% | +3.70 pp | -14.6% | -33.7% |
| Full 2005-25, H=3 (includes selection window) | 5.06% | 1.49% | +3.56 pp | -16.5% | -55.2% |
| Full 2005-25, H=5 | 4.80% | 1.49% | +3.31 pp | -16.4% | -55.2% |
Excess CAGR exceeded 1 pp and 2 pp, and the drawdown was smaller than SPY's, in the later and full periods for both holds, but H=3's later margin over 2 pp is only 0.012 pp, and the unselected H=5 did better out of sample.

**Failed or discarded experiments.** A machine-learning "confidence" sizing model showed no ranking or payoff value on 2016-2019 and was dropped; moving-average exits showed no stable advantage over the time exit; a ten-session variant was examined in earlier work and not adopted. In this revision a mis-specified audit check was replaced (disclosed in the amendment file).

**Limitations.** Yahoo adjusted data; costs are assumptions (not broker fees) and are a large part of the result; the strategy is invested only ~13-18% of the time, so low drawdown comes with low upside capture versus SPY; the 2005-2007 cash leg is SHY, not bills; settlement uses a conservative bank-holiday approximation; the selected H did not generalise at its in-sample strength; ~450 trades over 21 years is a modest sample; the later window is not untouched.
