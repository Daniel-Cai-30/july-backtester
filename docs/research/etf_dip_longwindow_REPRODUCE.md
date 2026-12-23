# Reproduction (from the repository root, branch `revision/long-window-hold-selection`)
```
source venv/bin/activate
python scripts/stage_etf_dip_longwindow_inputs.py          # one Yahoo download (re-downloading changes adjusted prices ~1e-6; use the frozen files in output/frozen_inputs/ and their SHA-256 in manifest.json to reproduce exactly)
python scripts/freeze_etf_dip_longwindow_protocol.py        # protocol + code/data checksums (already done; amendment in PROTOCOL_AMENDMENTS.json)
bash scripts/run_etf_dip_longwindow_selection.sh            # 5 selection runs 2005-2014 on the truncated inputs
for h in 2 3 5 10 20; do bash scripts/audit_etf_dip_longwindow.sh etf-dip-lw-sel-h$h $h; done
python scripts/select_etf_dip_hold.py                       # writes selection/SELECTED_HOLD.json (refuses if frozen files changed)
bash scripts/run_etf_dip_longwindow_evaluation.sh           # 2015-2025 and 2005-2025 for the selected H and H=5
for k in eval full; do for h in 3 5; do bash scripts/audit_etf_dip_longwindow.sh etf-dip-lw-$k-h$h $h; done; done
python scripts/summarize_etf_dip_longwindow.py selection; python scripts/summarize_etf_dip_longwindow.py final
python report.py --all output/runs/<run folder>             # PDF tearsheet
```
Saved settings: `portfolio_settlement=gfv_aware`, seed 42, capital 100000, costs registered in `custom_strategies/etf_dip_longwindow.py` (QQQ/IWM/DIA 5 bps, SHY/BIL 2 bps), SPY entry cost 5 bps, `--provider parquet --parquet-dir <frozen dir>`; each run folder holds `config_snapshot.json`, `metrics.json`, ledger and fills. Tests: `python -m pytest tests/test_cash_transition.py tests/test_etf_dip_longwindow.py tests/test_select_etf_dip_hold.py tests/test_target_weight_portfolio.py`.
Note: this machine has no `rtk` binary; a pass-through shim in the session scratchpad was used so commands could carry the project's `rtk` prefix.
