# Submission: ETF Dip Mean Reversion, TEN-session time-only version

Strategy name in the code: **`ETF Dip time-only hold10 (BIL funded)`**
Branch: `pay-the-bills-ten-session`, built on top of upstream `zachisit/july-backtester` commit **`0b8f592709aa3b1e91f5a4a90f2229766442ab04`** (the tested framework base; the files below are new, no upstream file was changed).

## Strategy
- Universe QQQ, IWM, DIA; idle cash sits in BIL; benchmark SPY.
- **Entry:** an ETF's 3-session return is at or below -2%. If several qualify, the lowest volatility-adjusted dip score (3-session return / (20-day volatility x sqrt 3)) wins; an exact tie goes to the alphabetically earlier ticker. Bought at the next open.
- **Size:** fixed 50% of the account at entry, shares held without resizing; one active risk position at a time.
- **Exit (ten sessions, explicit):** the entry session is holding day one; after the **tenth** holding-session close an exit signal is generated and the sale happens at the next permitted open (pending until every share is sold). This is `max_hold=10` in [`etf_dip_hold_variants.py`](custom_strategies/etf_dip_hold_variants.py).
- No moving-average exit, confidence model, stop-loss or profit target.
- Costs 5 bps per side (QQQ/IWM/DIA), 2 bps (BIL); `gfv_aware` settlement (T+2 before 2024-05-28, T+1 from it).

Source files:
- [`custom_strategies/etf_dip_hold_variants.py`](custom_strategies/etf_dip_hold_variants.py): registers the hold variants (2/3/5/10/20). **Only ten is selected by the commands below.**
- [`custom_strategies/etf_dip_mean_reversion.py`](custom_strategies/etf_dip_mean_reversion.py): the signal state machine (`dip_signals`).
- [`custom_strategies/etf_dip_sma_variants.py`](custom_strategies/etf_dip_sma_variants.py): helper imported by the hold plugin (its moving-average exit is disabled for the time-only versions).
- Exact settings: [`docs/submission/hold10_settings.json`](docs/submission/hold10_settings.json). Pre-results freeze record with code checksums and selection rationale: [`docs/submission/FREEZE_2026-12-14.json`](docs/submission/FREEZE_2026-12-14.json).
- Audits ([`scripts/dip_reversion_audit_hold.py`](scripts/dip_reversion_audit_hold.py), [`scripts/dip_exit_settlement_audit_hold.py`](scripts/dip_exit_settlement_audit_hold.py)), tests (`tests/test_etf_dip_*.py`), data staging ([`scripts/stage_etf_dip_inputs.py`](scripts/stage_etf_dip_inputs.py)), run script ([`scripts/run_hold10_backtest.sh`](scripts/run_hold10_backtest.sh)).

## Framework version tested
upstream commit `0b8f592709aa3b1e91f5a4a90f2229766442ab04`; Python **3.12.9**; upstream `requirements.txt` at that commit (pandas 2.2.3, numpy 2.3.0, pyarrow 21.0.0, matplotlib 3.10.1, exchange-calendars 4.10.1, ft-pandas-ta 0.3.16, PyYAML 6.0.2). The exact installed set is in [`docs/submission/requirements-tested-freeze.txt`](docs/submission/requirements-tested-freeze.txt). No API key or credentials are needed; uploads are disabled.

## Install
```bash
git clone -b pay-the-bills-ten-session https://github.com/Daniel-Cai-30/july-backtester.git
cd july-backtester
python3.12 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```
(The branch is based on upstream `0b8f592`; the fork's `main` may be newer.)

## Data
Raw market data is **not** committed. The run used one frozen Yahoo Finance total-return (auto-adjusted) download of QQQ, IWM, DIA, BIL, SPY covering 2018-11-27 to 2025-12-31, with SHA-256 hashes in [`docs/submission/data_manifest_2018-11-27_to_2025-12-31.json`](docs/submission/data_manifest_2018-11-27_to_2025-12-31.json). Re-create it (this repeats the Yahoo download; Yahoo prices drift by about 1e-6 between downloads, so hashes and the last digits of results can differ; the staging script refuses to download anything after 2025-12-31):
```bash
python scripts/stage_etf_dip_inputs.py --out output/frozen_inputs/etf_dip_yahoo_total_return_2020_2025 --start 2020-01-01 --end 2025-12-31
```

## Reproduce (normal costs, 2023-01-01 to 2025-12-31, ten sessions)
```bash
python main.py --provider parquet \
  --parquet-dir output/frozen_inputs/etf_dip_yahoo_total_return_2020_2025 \
  --start 2023-01-01 --end 2025-12-31 --capital 100000 \
  --portfolio-strategy "ETF Dip time-only hold10 (BIL funded)" \
  --set portfolio_settlement=gfv_aware --seed 42 \
  --name etf-dip-hold10-2023_2025 --no-upload-s3
python report.py --all output/runs/etf-dip-hold10-2023_2025_<timestamp>      # PDF + Markdown tearsheet
python scripts/dip_reversion_audit_hold.py output/runs/<run folder> --sma none --hold 10         # 25 checks
python scripts/dip_exit_settlement_audit_hold.py output/runs/<run folder> --sma none --hold 10  # 8 checks
```
Doubled-cost stress: add `--set 'portfolio_cost_bps={"QQQ":10.0,"IWM":10.0,"DIA":10.0,"BIL":4.0}'`. `bash scripts/run_hold10_backtest.sh 2023_2025 [stress]` wraps these. Always pass `--hold 10` to the audits.

## Results, 2023-01-03 to 2025-12-31 (752 sessions, $100,000 start, normal costs)
| Metric | Ten-session strategy |
|---|---|
| Net CAGR | +8.88% (BIL +4.78%, excess +4.10 pp; SPY +22.78%) |
| Max drawdown | -9.05% (SPY -18.76%) |
| Sharpe (mean daily excess of BIL / stdev x sqrt 252) | 0.52 |
| Final NAV | $128,884 |
| Closed trades / average hold | 43 / 10.00 sessions |
| Average risk exposure / total costs | 28.6% / $3,117 |
| Doubled costs (10 / 4 bps) | CAGR +7.84% (+3.07 pp), max drawdown -9.24% |

Annual returns 2023 / 2024 / 2025: +3.28% / +8.83% / +14.66% (BIL 4.91% / 5.19% / 4.15%). Earlier windows and details: [`docs/submission/RESULTS_hold10.md`](docs/submission/RESULTS_hold10.md). Repository-generated tearsheet: [`docs/submission/ETF_Dip_hold10_NORMAL-COST_2023-2025_tearsheet.pdf`](docs/submission/ETF_Dip_hold10_NORMAL-COST_2023-2025_tearsheet.pdf).

## Verification
Packaged files match the checksums in the freeze record made before any ten-session 2023-2025 result existed. A clean clone at the base commit plus only these files reproduced the tested run exactly (identical ledger, fills, signals and returns) and passed the 25 + 8 audit checks. Tests: `python -m pytest tests/test_etf_dip_*.py` (56 passed, 1 skipped).

## Research limitations
- Ten sessions was selected after reviewing 2008-2015 and 2015-2022 holding-period comparisons; that choice is not independent of those periods. 2023-2025 is later-period research, not an untouched holdout (the five-session 2023-2025 results had already been seen).
- In 2023-2025 the ten-session version was **not** distinguishable from the original five-session strategy (excess CAGR +0.16 pp, 90% bootstrap interval about -4.8 to +5.1 pp), with a lower Sharpe and slightly deeper drawdown.
- Higher return over earlier periods came mostly from more time invested (about 26-29% average exposure vs about 18-19%) and higher market sensitivity, not clearly from a stronger mean-reversion effect.
- One historical path, simulated hypothetical accounts, Yahoo total-return data, assumed costs; no 2026 prices were used. Research code, not investment advice.
