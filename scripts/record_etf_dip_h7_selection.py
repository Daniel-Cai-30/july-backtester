"""Write the dated selection record for the revision (H, entry threshold, return lookback) using 2005-01-01..2014-12-31 ONLY.

Re-derives the table from the frozen Yahoo inputs truncated at 2014-12-31 (no later price is read) with the fast stand-alone
simulator in scripts/walk_forward_etf_dip.py (validated against the engine: identical trade counts, CAGR within 0.12 pp).
Criterion: net Sharpe versus the SHY/BIL cash benchmark, sqrt(252)*mean(excess)/sd(excess, ddof=1); eligible = >= 10 entries in the
window; highest wins; exact tie -> shorter hold, then less negative threshold... (see tie rule below). Nothing here is used after selection.
"""
import datetime as dt
import hashlib
import itertools
import json
import sys
from pathlib import Path

sys.argv = [sys.argv[0], "--end", "2014-12-31"]          # make the simulator module load only data <= 2014-12-31
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                                        # noqa: E402
import pandas as pd                                       # noqa: E402
import walk_forward_etf_dip as w                          # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/submission_h7"
MIN_TRADES = 10


def main():
    idx, o, c, cash, cc, spy, first = w.load()
    assert idx[-1] <= pd.Timestamp("2014-12-31"), idx[-1]
    cashv = cash.fillna(0.0).values
    fc, rows = {}, []
    dates = idx[first:]
    for H, thr, lb in itertools.product(w.HOLDS, w.THRESHOLDS, w.LOOKBACKS):
        r, e = w.simulate(H, thr, lb, o, c, cash, cc, first, fc)
        ex = r[first:] - cashv[first:]
        rows.append(dict(hold_sessions=H, threshold=thr, lookback_sessions=lb, entries=int(e[first:].sum()),
                         net_cagr=w.cagr(r[first:], dates), cash_cagr=w.cagr(cashv[first:], dates),
                         sharpe_vs_cash=float(w.sharpe(ex)), max_drawdown=w.maxdd(r[first:])))
    df = pd.DataFrame(rows)
    df["eligible"] = df.entries >= MIN_TRADES
    df["excess_cagr_pp"] = 100 * (df.net_cagr - df.cash_cagr)
    el = df[df.eligible & df.sharpe_vs_cash.notna()].copy()
    # highest Sharpe; exact tie -> shorter hold, then larger |threshold|... deterministic order below
    el = el.sort_values(["sharpe_vs_cash", "hold_sessions", "threshold", "lookback_sessions"], ascending=[False, True, False, True])
    el["rank"] = range(1, len(el) + 1)
    sel = el.iloc[0]
    df = df.merge(el[["hold_sessions", "threshold", "lookback_sessions", "rank"]], how="left", on=["hold_sessions", "threshold", "lookback_sessions"])
    df.sort_values(["rank"]).to_csv(OUT / "selection_table_2005_2014.csv", index=False, float_format="%.6f")
    chosen = dict(hold_sessions=int(sel.hold_sessions), threshold=float(sel.threshold), lookback_sessions=int(sel.lookback_sessions),
                  sharpe_vs_cash=float(sel.sharpe_vs_cash), entries=int(sel.entries))
    code = ROOT / "scripts/walk_forward_etf_dip.py"
    meta = {
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "selected": chosen,
        "window": ["2005-01-01", "2014-12-31"], "last_session_read": str(idx[-1].date()),
        "criterion": "net Sharpe vs SHY/BIL cash benchmark, sqrt(252)*mean(excess)/sd(excess, ddof=1); eligible: >= 10 entries in the window",
        "tie_break": "exact tie -> shorter hold, then the less strict (larger) threshold, then the shorter lookback",
        "grid": {"hold_sessions": w.HOLDS, "threshold": w.THRESHOLDS, "lookback_sessions": w.LOOKBACKS, "settings": 60},
        "grid_size_eligible": int(len(el)),
        "simulator": "scripts/walk_forward_etf_dip.py (fast stand-alone simulator, not the engine; no settlement lock)",
        "sha256_simulator": hashlib.sha256(code.read_bytes()).hexdigest(),
    }
    (OUT / "selection_2005_2014.json").write_text(json.dumps(meta, indent=1))
    top = el.head(8)
    print(top[["rank", "hold_sessions", "threshold", "lookback_sessions", "entries", "net_cagr", "excess_cagr_pp", "sharpe_vs_cash", "max_drawdown"]].to_string(index=False))
    print("selected:", chosen)


if __name__ == "__main__":
    main()
