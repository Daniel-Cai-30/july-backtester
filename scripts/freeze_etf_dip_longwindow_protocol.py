"""Freeze the long-window protocol (code, data, protocol text, environment) BEFORE any strategy performance is computed.
    python scripts/freeze_etf_dip_longwindow_protocol.py
Writes output/longwindow_2005_2025/PROTOCOL_FREEZE.json and copies the code to output/frozen_code/longwindow_protocol_2026-12-16/.
"""
import glob, hashlib, json, os, platform, shutil, subprocess, sys
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output/longwindow_2005_2025")
PROTOCOL = "docs/research/etf_dip_longwindow_PROTOCOL_2026-12-16.md"
CODE = ["custom_strategies/etf_dip_longwindow.py", "custom_strategies/etf_dip_mean_reversion.py",
        "helpers/target_weight_portfolio.py", "helpers/target_weight_runner.py", "helpers/registry.py", "trade_analyzer/portfolio_report.py",
        "main.py", "report.py", "config.py", "version.py",
        "scripts/stage_etf_dip_longwindow_inputs.py", "scripts/select_etf_dip_hold.py", "scripts/summarize_etf_dip_longwindow.py",
        "scripts/run_etf_dip_longwindow_selection.sh", "scripts/run_etf_dip_longwindow_evaluation.sh", "scripts/audit_etf_dip_longwindow.sh",
        "scripts/dip_longwindow_audit.py", "scripts/dip_longwindow_exit_audit.py", "scripts/freeze_etf_dip_longwindow_protocol.py",
        "tests/test_cash_transition.py", "tests/test_etf_dip_longwindow.py", "tests/test_select_etf_dip_hold.py"]
DATA_DIRS = ["output/frozen_inputs/etf_dip_longwindow_full_2003_2025", "output/frozen_inputs/etf_dip_longwindow_selection_2003_2014"]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    os.makedirs(OUT, exist_ok=True)
    cdir = os.path.join(ROOT, "output/frozen_code/longwindow_protocol_2026-12-16"); os.makedirs(cdir, exist_ok=True)
    for c in CODE:
        shutil.copy(os.path.join(ROOT, c), os.path.join(cdir, c.replace("/", "__")))
    data = {}
    for d in DATA_DIRS:
        for f in sorted(glob.glob(os.path.join(ROOT, d, "*"))):
            data[os.path.relpath(f, ROOT)] = sha(f)
    pip = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True).stdout.splitlines()
    frz = {"frozen_utc": pd.Timestamp.utcnow().isoformat(),
           "statement": "Saved before any strategy performance (selection, evaluation or full period) was computed. Only synthetic-price smoke tests and data-availability checks (first dates, completeness) preceded it.",
           "protocol_file": PROTOCOL, "protocol_sha256": sha(os.path.join(ROOT, PROTOCOL)),
           "sha256_code": {c: sha(os.path.join(ROOT, c)) for c in CODE}, "sha256_data": data, "code_copy": os.path.relpath(cdir, ROOT),
           "repository": {"git_head": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
                          "modified_or_untracked": git("status", "--short").splitlines(),
                          "note": "several plugins are untracked, so the code copy + SHA-256 above, not the commit, is the exact freeze"},
           "environment": {"python": sys.version, "platform": platform.platform(), "pip_freeze": pip},
           "parameters": {"windows": {"selection": ["2005-01-01", "2014-12-31"], "evaluation": ["2015-01-01", "2025-12-31"], "full": ["2005-01-01", "2025-12-31"]},
                          "candidates": [2, 3, 5, 10, 20], "capital": 100000, "settlement": "gfv_aware", "seed": 42,
                          "costs_bps": {"QQQ": 5, "IWM": 5, "DIA": 5, "SHY": 2, "BIL": 2}, "spy_entry_cost_bps": 5, "cash_transition": ["SHY", "BIL", "2007-06-27"]}}
    if os.path.exists(os.path.join(OUT, "PROTOCOL_AMENDMENTS.json")):
        frz["amendments"] = json.load(open(os.path.join(OUT, "PROTOCOL_AMENDMENTS.json")))
    json.dump(frz, open(os.path.join(OUT, "PROTOCOL_FREEZE.json"), "w"), indent=1)
    print("frozen:", len(CODE), "code files,", len(data), "data files; protocol sha256", frz["protocol_sha256"][:16])


if __name__ == "__main__":
    main()
