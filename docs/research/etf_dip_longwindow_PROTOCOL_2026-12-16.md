# ETF dip, long-window holding-period protocol — saved 2026-12-16, BEFORE any strategy performance was computed

Branch `revision/long-window-hold-selection` (local only; nothing pushed or published). The published submission, its frozen
code (`output/frozen_code/*`), frozen inputs, runs and reports are not modified. Everything new is written under
`output/longwindow_2005_2025/`, `output/frozen_inputs/etf_dip_longwindow_*` and run folders named `etf-dip-lw-*`.

## 1. Windows (actual XNYS sessions inside these dates)
| Purpose | Dates |
|---|---|
| Selection of the holding period | 2005-01-01 .. 2014-12-31 (first session 2005-01-03) |
| Later evaluation | 2015-01-01 .. 2025-12-31 |
| Full-period reporting | 2005-01-01 .. 2025-12-31 |

**Disclosure.** Earlier research in this project already examined parts of the later window (a 2016-2019 validation, the 2020-2025
final test of the five-session time-only rule, a 2015-2022 holding-period sensitivity and a 2023-2025 ten- vs five-session
comparison) and examined 2008-2014 (development). The five-session baseline and the candidate grid came from that work. 2015-2025 is
therefore described only as **chronological out-of-sample under this selection procedure**, not as a completely untouched historical
holdout; the 2005-2007 part of the selection window is new. The full 2005-2025 period includes the selection window and is never called
out-of-sample. Nothing in 2026 is downloaded or used.

## 2. Candidates, criterion, tie-break (fixed; the grid is not expanded)
H in {2, 3, 5, 10, 20} sessions. Criterion: net Sharpe versus the cash benchmark
`sqrt(252) * mean(r_strategy - r_cash) / sample_std(r_strategy - r_cash)` (ddof = 1) on daily NAV returns, 2005-2014 only, every candidate on
identical dates, each a fresh continuous $100,000 account. Highest wins; exact tie -> shorter H; undefined scores (fewer than 2
observations, non-finite, or zero excess volatility) excluded; all undefined -> H = 5 with a fallback flag. Open positions are marked at
the 2014-12-31 close; no later price exists in the selection inputs (a truncated copy of the download is used), so no selection-period trade
can be finished with a later price. Not forced to ten sessions. 2015+ results never influence the choice. The selection table and chosen H are
saved (`selection/SELECTION_TABLE.csv`, `selection/SELECTED_HOLD.json`) before any 2015-2025 strategy run; `select_etf_dip_hold.py` refuses to run
if any frozen file below changed.

## 3. Trading rules (identical to the audited time-only control; `dip_signals` is imported unchanged)
Risk ETFs QQQ, IWM, DIA. At close t: three-session return `close[t]/close[t-3]-1 <= -2%` qualifies. Rank by `dip_score = r3 / (vol20 * sqrt(3))`,
vol20 = sample (ddof 1) std of the last 20 daily returns ending at t; most negative wins; exact tie -> alphabetically first ticker; missing history or zero vol skipped.
Buy 50% of current account equity at the **next open**; shares are held untouched (band 100%: no top-ups, trims, averaging). One active risk
position; no confidence model, moving-average exit, profit target or stop. Exit: the entry session is holding day one; the exit signal is generated at
the H-th holding close and executes at the following eligible open. A pending exit persists until every share is sold; while risk shares remain (engine-backed
probe, `entry_blocked`) no new position starts. The close that generates an exit cannot start an entry. The state machine starts flat at the first window session,
so nothing is carried in from warm-up history (indicator history only).

## 4. Costs and settlement
Costs are assumed all-in per-side costs charged **once per fill by the engine** as basis points of traded notional: QQQ/IWM/DIA 5 bps, SHY and BIL 2 bps. The engine's
slippage/commission config keys are not used by the target-weight path, so nothing is double counted; no interest is added (Yahoo total-return prices carry distributions).
SPY benchmark: one 5 bps entry cost (`portfolio_benchmark_cost_bps`, unchanged from the earlier work). Settlement `gfv_aware` (Reg T cash account): sale proceeds are receivables that
settle T+2 before 2024-05-28 and T+1 from it, counted in sessions that are XNYS sessions **minus US federal bank holidays** (conservative approximation of a broker clearing
calendar; it also drops a few NYSE sessions that fall on a Saturday-observed federal holiday); risk purchases may use unsettled proceeds but those shares are locked until those
proceeds settle; the cash sleeve is bought with settled cash only. Each run also simulates `settled_only` and `immediate` for comparison; `gfv_aware` is the headline. Seed 42.

## 5. Data and cash proxy
Yahoo Finance via yfinance, `auto_adjust=True` (total return), downloaded once for QQQ, IWM, DIA, SPY, SHY, BIL, 2003-01-01 .. 2025-12-31 (warm-up before 2005), frozen as parquet with
SHA-256 in `output/frozen_inputs/etf_dip_longwindow_full_2003_2025/manifest.json`. The selection runs read a **truncated copy** (<= 2014-12-31,
`etf_dip_longwindow_selection_2003_2014`, own manifest). An adjusted price *level* on an early date depends on later distributions; daily returns, the only quantity the rules use, do not.
All six series have every XNYS session from their first bar (checked). BIL's first Yahoo bar is 2007-05-30 (the fund launched 2007-05-25), with thin early volume.

**Cash policy (fixed by availability, not performance).** Idle cash is held in **SHY** until the open of **2007-06-27**, the 21st BIL session (the first session after 20 complete BIL sessions,
the same 20-session convention as the volatility window), and in **BIL** afterwards. No pre-inception BIL price is invented. SHY (1-3 year Treasuries, duration about 1.9 years)
carries interest-rate and price risk BIL (1-3 month bills, duration about 0.1 year) does not; the 2005-2007 results include that extra risk and a different yield, so they are not a bill-only record.
The strategy, the cash benchmark and the audits all use the same policy. The switch is executed by the engine with real trades: sell SHY at the 2007-06-27 open (2 bps), the proceeds are a
receivable on the normal settlement calendar and earn nothing until they settle, then buy BIL at the actual BIL open with settled cash only (2 bps). Different SHY/BIL price levels create no return because
only share counts and prices move. An existing risk position is never touched by the switch (no top-up, trim or sale). **Cash benchmark** = a cash-only account (zero risk weights) run through the same engine,
so it carries the same entry, switch and settlement frictions; pre-BIL observations are SHY, labelled "SHY/BIL", never "BIL".

**Engine extension (smallest necessary, tested, opt-in).** `simulate_target_weights(..., cash_transition=(new_symbol, effective_date))`, registry field `cash_transition`, runner helpers `resolve_cash_policy`
and a `late_products` session check. With `cash_transition=None` every path is unchanged (161 existing target-weight tests pass; 12+ new tests in `tests/test_cash_transition.py`, `tests/test_etf_dip_longwindow.py`).
Known approximation: an entry between the SHY sale and its settlement is sized with the planned (deferred) BIL purchase fee, so it can be at most 0.5 x 2 bps x 0.5 = 0.5 bp of position short of 50%; the audit allows exactly that and nothing more.

## 6. Evaluation and reporting
Later evaluation 2015-01-01 .. 2025-12-31: (1) the selected H, (2) fixed H = 5; fresh $100,000 accounts, all idle cash bought into BIL at the first open (2 bps), continuous (no annual reset), same data, costs, settlement. If H = 5 is selected the
two are the same strategy and are reported once. Full period 2005-2025: selected H and fixed 5, continuous from $100,000, no splicing of separately initialised accounts, no averaging of period CAGRs. At the final endpoint holdings and
receivables are valued normally (close; receivables at face); no post-period fills. Reported for the selection table, later evaluation and full period: net CAGR, cash-benchmark CAGR and excess (pp), max drawdown vs SPY on identical dates, Sharpe
(definition above), calendar-year returns, trade count, average actual holding period, average risk exposure, total costs, delayed/partial/missed executions, ending positions and unsettled proceeds; and for later evaluation and full period explicit
statements: excess CAGR > 1 pp? >= 2 pp? |max drawdown| strictly smaller than SPY's? CAGR = `(NAV_end/NAV_0)^(252/sessions) - 1`. Results are reported even if a target is missed.
Audits (accounting, execution, settlement, no-look-ahead, plus the SHY/BIL checks) are parameterised for H and the transition, not weakened (`dip_longwindow_audit.py`, `dip_longwindow_exit_audit.py`).

## 7. Code version and checksums
See `PROTOCOL_FREEZE.json` (git HEAD, untracked/modified files, Python and package versions, SHA-256 of every code file, data file and of this protocol). `select_etf_dip_hold.py` verifies them.
