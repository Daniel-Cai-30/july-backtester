# Long-window holding-period study — results summary (generated 2026-12-16; local branch, nothing published)

Protocol saved first: `docs/research/etf_dip_longwindow_PROTOCOL_2026-12-16.md` (checksums in `output/longwindow_2005_2025/PROTOCOL_FREEZE.json`; one audit-only amendment, below).
Full tables with calendar-year returns: `output/longwindow_2005_2025/results/RESULTS.md` and `SELECTION_RESULTS.md`.

## Selection, 2005-01-03 .. 2014-12-31 (only data used to choose H)
| H | 2 | **3** | 5 | 10 | 20 |
|---|---|---|---|---|---|
| Net CAGR | 0.64% | **6.39%** | 3.99% | 4.64% | 4.98% |
| Cash (SHY/BIL) CAGR | 1.11% | 1.11% | 1.11% | 1.11% | 1.11% |
| Net Sharpe vs cash | -0.042 | **0.683** | 0.371 | 0.402 | 0.404 |
| Max DD (SPY -55.19%) | -22.6% | -16.5% | -16.4% | -27.3% | -26.3% |
| Closed trades | 229 | 212 | 178 | 128 (+1 open) | 82 |
Selected **H = 3** by the pre-declared rule (no tie, no fallback).

## Later evaluation 2015-01-02 .. 2025-12-31 (chronological out-of-sample under this selection; not an untouched holdout)
| | Selected H=3 | Fixed H=5 |
|---|---|---|
| Net CAGR | 3.86% | 5.55% |
| Cash-benchmark CAGR | 1.84% | 1.84% |
| Excess CAGR | **+2.01 pp** | +3.70 pp |
| Max DD (SPY -33.72%) | -15.12% | -14.60% |
| Sharpe vs cash | 0.318 | 0.479 |
| Trades / avg hold | 241 / 3.00 | 205 / 5.00 |
| Avg risk exposure | 13.1% | 18.6% |
| Costs ($ on $100k start) | $17,985 | $17,051 |
| Excess > 1 pp / >= 2 pp / smaller |DD| than SPY | YES / YES (2.0124, a margin of 0.012 pp) / YES | YES / YES / YES |

## Full period 2005-01-03 .. 2025-12-31 (includes the selection window; NOT out-of-sample)
| | Selected H=3 | Fixed H=5 |
|---|---|---|
| Net CAGR | 5.06% | 4.80% |
| Cash-benchmark CAGR (SHY/BIL) | 1.49% | 1.49% |
| Excess CAGR | +3.56 pp | +3.31 pp |
| Max DD (SPY -55.19%) | -16.46% | -16.44% |
| Sharpe vs cash | 0.503 | 0.426 |
| Trades / avg hold | 453 / 3.00 | 383 / 5.00 |
| Costs | $51,714 | $38,804 |
| Excess > 1 pp / >= 2 pp / smaller |DD| than SPY | YES / YES / YES | YES / YES / YES |
Both continuous $100,000 accounts; nothing spliced or averaged. Ending state: all in BIL, no risk position, $0 unsettled (every exit completed on time; 0 delayed, split or missed executions, 0 blocked signals for H=3 and H=5 in the later and full runs).

## What to take from it, honestly
* The selected H=3 passes every stated target in both periods, but **the later-period excess over cash (2.01 pp) clears the 2 pp line by 0.012 pp and the fixed five-session comparator beat it by 1.7 pp**. In-sample, H=3's Sharpe (0.68) was far above its neighbours (0.37-0.40), which is a sign the selection partly captured noise: the edge did not persist at the same size. Do not present H=3's selection-window figures as expected performance.
* Large drawdown advantage vs SPY is mostly because the strategy is invested only ~13-18% of sessions on average (50% when holding); it also forgoes SPY's return (SPY was far ahead in most years).
* Costs are a large share of the result ($18k-52k on a $100k start, assumed 5 bps/2 bps per side); the doubled-cost stress was not part of this protocol and was not run.
* Pre-2007-06-27 results carry SHY's extra interest-rate risk; SHY/BIL cash-benchmark figures are labelled SHY/BIL, never BIL.

## Verification
* Engine extension (`cash_transition`): 12 new engine tests + 4 plugin/runner tests + selection-rule tests; 238 tests (existing target-weight and ETF-dip suites included) pass.
* Audits per run (independent re-derivation of signals, fills, costs, settlement lag, locked-share rules, NAV identity, settled-cash replay of every cash purchase, SHY/BIL switch identity, cash benchmark rebuilt independently, prefix causality of the fill-aware probe): selection 5 x (34 + 8) pass; evaluation 2 x (27 + 8) pass; full 2 x (34 + 8) pass. Logs: `output/longwindow_2005_2025/audits/`.
* The full-period ledgers equal the selection-run ledgers over 2005-2014 exactly (max difference 0.0): no later information entered earlier decisions.
* Amendment 1 (audit script only, `PROTOCOL_AMENDMENTS.json`): one check, "no artificial NAV jump", compared the whole-NAV change to 0.5% and failed in all five selection runs because a held ETF moved; it was replaced by an exact identity (relative error 1e-17) and the audit code re-frozen. It was made after seeing audit failures, not performance figures.
* Known engine approximation, quantified and allowed by the audit: an entry between the SHY sale and its settlement may be at most 0.5 bp of position short of 50%.
* Runtimes measured: selection runs 5-14 s each (36 s for all five in parallel); full-period runs 41-48 s. The full-history probe replay was therefore not a bottleneck and was not changed.

## Deliverables
PDFs (repository `report.py`): `output/longwindow_2005_2025/pdf/ETF_Dip_hold{3,5}_{later_eval_2015_2025,full_2005_2025}.pdf`. Write-up: `docs/research/etf_dip_longwindow_ONE_PAGE.md`. Reproduction: `docs/research/etf_dip_longwindow_REPRODUCE.md`.
