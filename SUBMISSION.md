# Submission: ETF dip mean reversion, selected H=7 / -3% / 3-session version (with the fixed H=5 baseline)

Branch: `revision-h7-thr3-selected` (fork `Daniel-Cai-30/july-backtester`), built on upstream `zachisit/july-backtester` commit **`0b8f592709aa3b1e91f5a4a90f2229766442ab04`** (framework `version.py` 1.18.0).
The original `pay-the-bills-ten-session` branch is untouched. Nothing here changes upstream.

## Exact strategy settings
| | Selected (this revision) | Fixed baseline Zach requested |
|---|---|---|
| Strategy name in code | `ETF Dip selected H7 thr3 lb3 (SHY/BIL funded)` | `ETF Dip long-window hold5 (SHY/BIL funded)` |
| Holding period | **7** sessions | 5 sessions |
| Entry threshold (cumulative return over the lookback) | **<= -3%** | <= -2% |
| Return lookback | 3 sessions | 3 sessions |
Common: QQQ/IWM/DIA; one position; 50% of account equity at entry; the dip score = lookback return / (20-session sample volatility x sqrt(lookback)), lowest wins, ties to the alphabetically earlier ticker; signals use closes up to the signal close; fill at the **next permitted open**; fixed shares; time-only exit; no stops, targets, trend filters or confidence sizing.

**How holding sessions are counted.** The entry session (the open at which the shares are first owned) is holding day one. After the close of holding day **H** an exit signal is generated (target weight 0). The sale executes at the **next permitted open** (the session after day H) and the instruction stays pending until every share is sold (shares locked by unsettled funds can delay it; none were delayed in these runs). A close that generates an exit cannot start an entry; an entry is also blocked while old shares remain (engine-backed check). Independent audits confirm 7.00 / 5.00 sessions owned on average and no trade held longer.

**Cash policy.** Idle cash is held in **SHY until the open of 2007-06-27** (the 21st BIL session; BIL's first Yahoo bar is 2007-05-30) and in **BIL afterwards**, with real sales, purchases, costs and settlement (the audits verify the single SHY sale at that open and the first BIL purchase at the actual BIL open). SHY is a 1-3 year Treasury ETF, a **proxy with interest-rate risk, not a literal cash balance**, so the 2005-2007 results are not a bill-only record. The cash-only benchmark follows the identical SHY/BIL policy over identical dates, through the same engine.
**Costs** (agree with the saved configuration, charged once per fill, checked by the audit): **5 bps per side** QQQ/IWM/DIA, **2 bps per side** SHY/BIL; SPY buy-and-hold carries one 5 bp entry cost. **Settlement**: `gfv_aware` (Reg T cash account; T+2, T+1 from 2024-05-28; calendar = XNYS sessions minus US federal bank holidays, a conservative approximation, not a certified broker clearing calendar; it can differ from a real clearing calendar around some holidays). The model was not changed.
**Income treatment.** All series (strategy ETFs, SHY/BIL, benchmark, SPY) use the same Yahoo `auto_adjust=True` total-return prices; the engine adds no separate interest or dividends (`price_basis=as_supplied`), so nothing is counted twice.

## Results (generated from the saved ledgers: [`docs/submission_h7/RESULTS.md`](docs/submission_h7/RESULTS.md))
Definitions: CAGR = (final NAV / initial NAV)^(252 / sessions) - 1; excess CAGR = strategy CAGR - cash-benchmark CAGR in percentage points; Sharpe vs cash = sqrt(252) x mean(daily excess) / sample sd; maximum drawdown from daily NAV; all threshold tests on unrounded values.

**MAIN: 2015-01-02 .. 2025-12-31, fresh $100,000 accounts (fixed parameters; not a blind holdout, see below)**
| | Selected H7 / -3% | Fixed H5 / -2% |
|---|---|---|
| Net CAGR after costs | 7.42% | 5.55% |
| Cash-benchmark CAGR | 1.84% | 1.84% |
| Excess CAGR (pp) | +5.574 | +3.704 |
| Reaches 1 pp / 2 pp? | YES / YES | YES / YES |
| Strategy max drawdown | -15.99% | -14.60% |
| SPY max drawdown | -33.72% | -33.72% |
| Drawdown requirement passes? | YES | YES |
Trades 112 / 205, total costs $10,959 / $17,051, average risk exposure 14.2% / 18.6% (50.2% / 50.1% while holding), Sharpe vs cash 0.712 / 0.479, ending NAV $219,324 / $180,874, no terminal position or receivable. Calendar-year returns are in RESULTS.md.

**SUPPORTING: continuous 2005-01-03 .. 2025-12-31 (includes the 2005-2014 selection window; NOT out-of-sample)**
Selected: net CAGR 7.68%, cash 1.49%, excess +6.183 pp, max drawdown -15.99% vs SPY -55.19%. Baseline: 4.80%, 1.49%, +3.310 pp, -16.44% vs -55.19%. **Zach's full-period requirements (excess 1-2 pp a year, drawdown smaller than SPY) are met by both versions**, judged on the full-period runs themselves.
Comparing the selected version with the baseline changes **both** the threshold and the hold, so it does not isolate the holding-period effect. Under the stricter `settled_only` model the selected CAGR is 6.00% (2015-2025) / 5.69% (full) and the baseline's full-period excess is +1.41 pp (still above 1 pp, below 2 pp; both drawdowns still smaller than SPY's).

## Selection record and research disclosures
- [`docs/submission_h7/SELECTION_RECORD_2026-12-23.md`](docs/submission_h7/SELECTION_RECORD_2026-12-23.md) (+ `selection_table_2005_2014.csv`, `selection_2005_2014.json`): H=7, -3%, 3 chosen from 60 settings on 2005-01-01..2014-12-31 only. **Written on 2026-12-23, after earlier research; not a pre-registration.**
- The earlier frozen protocol of 2026-12-16/17 (H=3 selected from {2,3,5,10,20}) is preserved in `docs/research/` (`longwindow_records/`). The walk-forward study is in `docs/research/walkforward/` and was not repeated.
- **2015-2025 is not an untouched or blind holdout.** Its results, and alternative settings, were inspected during earlier research, and the 60-setting grid was widened after H=3/H=5 later-period results were known. The selection itself reads no price after 2014-12-31.
- The pre-backtest code, configuration, dependency and data checksums of this revision: [`docs/submission_h7/FREEZE_2026-12-23.json`](docs/submission_h7/FREEZE_2026-12-23.json) (dated when it was written, after the research above), [`requirements-tested-freeze.txt`](docs/submission_h7/requirements-tested-freeze.txt), [`data_manifest.json`](docs/submission_h7/data_manifest.json), [`data_checksums.sha256`](docs/submission_h7/data_checksums.sha256).

## Audits and tests
Four runs, each audited by `scripts/dip_longwindow_audit.py` (27 checks for 2015-2025, 34 for the full period; independent signal re-derivation, next-open fills, 50% sizing, holding counts, no overlap/resizing, costs once, SHY/BIL switch, settlement, NAV reconciliation, metrics reproduce) and `scripts/dip_longwindow_exit_audit.py` (8 checks): **all pass** (logs in `docs/submission_h7/audits/`). The audit script was parameterised (`--threshold`, `--lookback`; the dip score now uses sqrt(lookback) instead of a hard-coded sqrt(3)); its defaults reproduce the earlier audits. The baseline re-run reproduces the earlier H=5 runs to the cent. Tests: `python -m pytest tests/test_etf_dip_*.py tests/test_cash_transition.py tests/test_select_etf_dip_hold.py tests/test_target_weight_portfolio.py tests/test_engine_characterization.py` (271 passed).

## Framework version and engine changes
Upstream `0b8f592` (v1.18.0). The revision adds the SHY->BIL `cash_transition` to the target-weight path: `helpers/registry.py`, `helpers/target_weight_portfolio.py`, `helpers/target_weight_runner.py` (170 insertions, 22 deletions; `tests/test_cash_transition.py`). New plugins: `custom_strategies/etf_dip_revision.py` (selected), `etf_dip_longwindow.py` (baseline and earlier candidates), `etf_dip_mean_reversion.py` (signal state machine, unchanged), `etf_dip_hold_variants.py`, `etf_dip_sma_variants.py` (helpers).

## Dependencies
Python 3.12.9; pandas 2.2.3, numpy 2.3.0, pyarrow 21.0.0, matplotlib 3.10.1, exchange-calendars 4.10.1, ft-pandas-ta 0.3.16, PyYAML 6.0.2 (upstream `requirements.txt`; exact installed set in `docs/submission_h7/requirements-tested-freeze.txt`). No credentials or API keys; uploads are disabled.

## Data
Raw market data is **not committed**. One frozen Yahoo Finance (yfinance 0.2.65, `auto_adjust=True`) total-return download of QQQ, IWM, DIA, SPY, SHY, BIL, 2003-01-01..2025-12-31 (downloaded 2026-12-17), SHA-256 in `docs/submission_h7/data_checksums.sha256` and `data_manifest.json`. 2003-2004 is indicator warm-up only; reported results start at the first session on/after the start date. Nothing after 2025-12-31 is used or invented. Re-downloading changes adjusted prices by about 1e-6 and Yahoo may revise history, so hashes and the last digits of results can differ.

## Reproduce
```bash
git clone -b revision-h7-thr3-selected https://github.com/Daniel-Cai-30/july-backtester.git && cd july-backtester
python3.12 -m venv venv && source venv/bin/activate && pip install -r requirements.txt
python scripts/stage_etf_dip_longwindow_inputs.py          # Yahoo download into output/frozen_inputs/ (or restore the frozen files and run: shasum -a 256 -c docs/submission_h7/data_checksums.sha256)
bash scripts/run_etf_dip_h7_submission.sh                  # the four official runs (about 10 seconds)
bash scripts/audit_etf_dip_h7_submission.sh h7sub-sel-later 7 -0.03 3;  bash scripts/audit_etf_dip_h7_submission.sh h7sub-sel-full 7 -0.03 3
bash scripts/audit_etf_dip_h7_submission.sh h7sub-base-later 5 -0.02 3; bash scripts/audit_etf_dip_h7_submission.sh h7sub-base-full 5 -0.02 3
python scripts/summarize_etf_dip_h7.py                     # RESULTS.md from the saved ledgers
for r in output/runs/h7sub-*; do python report.py --all "$r"; done   # repository PDF tearsheets
```
Selection record: `python scripts/record_etf_dip_h7_selection.py` (2005-2014 only). Freeze: `python scripts/freeze_etf_dip_h7_revision.py`.

## Files
- One-page write-up: [`docs/submission_h7/ONE_PAGE_WRITEUP.md`](docs/submission_h7/ONE_PAGE_WRITEUP.md)
- PDFs (repository report system): [`1_MAIN_selected_..._2015-2025.pdf`](docs/submission_h7/pdf/1_MAIN_selected_H7_thr3_lb3_2015-2025.pdf) (main), [`2_FULL-PERIOD_selected_..._2005-2025_20-year_evidence.pdf`](docs/submission_h7/pdf/2_FULL-PERIOD_selected_H7_thr3_lb3_2005-2025_20-year_evidence.pdf) (the 20-year request), [`3_baseline_..._2015-2025.pdf`](docs/submission_h7/pdf/3_baseline_H5_thr2_lb3_2015-2025.pdf), [`4_FULL-PERIOD_baseline_..._2005-2025.pdf`](docs/submission_h7/pdf/4_FULL-PERIOD_baseline_H5_thr2_lb3_2005-2025.pdf)

## Limitations
Simulated hypothetical accounts on one historical path; Yahoo total-return data; assumed costs; conservative settlement calendar; SHY proxy in 2005-2007; about 14% average exposure means large lag versus SPY in rallies (7.42% vs 13.40% a year in 2015-2025); selection among 60 settings is noisy; 2015-2025 not blind. Research code, not investment advice.
