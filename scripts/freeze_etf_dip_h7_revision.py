"""Freeze the code, configuration, dependencies and data checksums used for the H7 / -3% / 3 revision, BEFORE its engine backtests.

Honest dating: written on the date it is run (recorded below). It is NOT presented as made before the earlier research;
that research (frozen protocol 2026-12-16/17, exploratory grid, walk-forward) is referenced in the statement field.
"""
import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/submission_h7"
CODE = ["custom_strategies/etf_dip_revision.py", "custom_strategies/etf_dip_longwindow.py", "custom_strategies/etf_dip_mean_reversion.py",
        "helpers/registry.py", "helpers/target_weight_portfolio.py", "helpers/target_weight_runner.py", "trade_analyzer/portfolio_report.py",
        "main.py", "report.py", "config.py", "version.py", "requirements.txt",
        "scripts/dip_longwindow_audit.py", "scripts/dip_longwindow_exit_audit.py", "scripts/audit_etf_dip_longwindow.sh",
        "scripts/walk_forward_etf_dip.py", "scripts/record_etf_dip_h7_selection.py", "scripts/freeze_etf_dip_h7_revision.py",
        "docs/submission_h7/SELECTION_RECORD_2026-12-23.md", "docs/submission_h7/selection_table_2005_2014.csv", "docs/submission_h7/selection_2005_2014.json"]
DATA_DIR = ROOT / "output/frozen_inputs/etf_dip_longwindow_full_2003_2025"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()

settings = {
    "selected": {"name": "ETF Dip selected H7 thr3 lb3 (SHY/BIL funded)", "hold_sessions": 7, "threshold": -0.03, "lookback_sessions": 3},
    "baseline": {"name": "ETF Dip long-window hold5 (SHY/BIL funded)", "hold_sessions": 5, "threshold": -0.02, "lookback_sessions": 3},
    "common": {"risk_etfs": ["QQQ", "IWM", "DIA"], "position_fraction": 0.5, "max_positions": 1, "vol_window": 20, "exit": "time only",
               "cost_bps_per_side": {"QQQ": 5, "IWM": 5, "DIA": 5, "SHY": 2, "BIL": 2}, "spy_entry_cost_bps": 5,
               "cash_policy": "SHY until the open of 2026-06-27 is wrong; see bil_transition", "bil_transition": "2007-06-27",
               "settlement": "gfv_aware (T+2, T+1 from 2024-05-28)", "capital": 100000, "seed": 42, "provider": "parquet (frozen Yahoo total-return download)",
               "periods": {"later": ["2015-01-01", "2025-12-31"], "full": ["2005-01-01", "2025-12-31"]}},
}
settings["common"]["cash_policy"] = "SHY until the open of the BIL transition date, BIL afterwards (engine cash_transition); benchmark follows the same policy"
rec = {
    "frozen_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    "statement": ("Written immediately before the engine backtests of the H7 / -3% / 3 revision and its H5 baseline re-run. NOT a pre-registration: it follows "
                  "the frozen protocol of 2026-12-16/17 (H3 selected), the exploratory 60-setting grid and the walk-forward study, all of which are research that already happened, "
                  "and the later period had been inspected. See docs/submission_h7/SELECTION_RECORD_2026-12-23.md."),
    "settings": settings,
    "git": {"head": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"), "upstream_base": "0b8f592709aa3b1e91f5a4a90f2229766442ab04",
            "uncommitted_files": git("status", "--short").splitlines()},
    "python": platform.python_version(), "platform": platform.platform(),
    "sha256_code": {f: sha(ROOT / f) for f in CODE if (ROOT / f).exists()},
    "sha256_data": {p.name: sha(p) for p in sorted(DATA_DIR.iterdir()) if p.is_file()},
}
(OUT / "FREEZE_2026-12-23.json").write_text(json.dumps(rec, indent=1))
(OUT / "requirements-tested-freeze.txt").write_text(subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True).stdout)
(OUT / "data_manifest.json").write_text((DATA_DIR / "manifest.json").read_text())
print("frozen", rec["frozen_utc"], "files", len(rec["sha256_code"]), "data", len(rec["sha256_data"]))
