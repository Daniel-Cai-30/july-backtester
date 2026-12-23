"""Select the holding period from the 2005-2014 selection runs ONLY (long-window protocol).

    python scripts/select_etf_dip_hold.py            # after scripts/run_etf_dip_longwindow_selection.sh

Criterion (fixed in the dated protocol before any run): net Sharpe versus the cash benchmark
    sqrt(252) * mean(daily strategy return - daily cash benchmark return) / sample std (ddof=1) of those excess returns,
where the daily cash benchmark is the cash-only account run through the SAME engine and SHY->BIL policy. Highest wins; an
exact tie goes to the SHORTER holding period; an undefined score (fewer than 2 observations, non-finite, or zero/NaN excess
volatility) is excluded; if every score is undefined, five sessions is retained and flagged as a fallback.
Refuses to run if any protocol-frozen file changed since the freeze (no later parameter changes).
"""
import glob
import hashlib
import json
import math
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output/longwindow_2005_2025")
CANDIDATES = [2, 3, 5, 10, 20]
FALLBACK = 5
SEL_START, SEL_END = "2005-01-01", "2014-12-31"
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()


def excess_sharpe(strategy: pd.Series, cash: pd.Series):
    """sqrt(252) * mean(excess) / sample std(excess); None when undefined."""
    ex = (strategy.astype(float) - cash.astype(float).reindex(strategy.index)).dropna()
    if len(ex) < 2 or not np.isfinite(ex.to_numpy()).all():
        return None
    sd = float(ex.std(ddof=1))
    if not np.isfinite(sd) or sd <= 1e-12:
        return None
    return float(math.sqrt(252) * ex.mean() / sd)


def choose(scores: dict, fallback: int = FALLBACK):
    """``(selected, fallback_used, reason)``. Highest score; exact tie -> shorter hold; undefined excluded."""
    ok = {h: s for h, s in scores.items() if s is not None and np.isfinite(s)}
    if not ok:
        return fallback, True, "all scores undefined: five sessions retained (fallback)"
    best = max(ok.values())
    tied = sorted(h for h, s in ok.items() if s == best)
    reason = "highest net Sharpe vs cash benchmark" + (f"; exact tie among {tied} -> shorter period" if len(tied) > 1 else "")
    return tied[0], False, reason


def check_frozen():
    freeze = json.load(open(os.path.join(OUT, "PROTOCOL_FREEZE.json")))
    changed = [f for f, h in freeze["sha256_code"].items() if sha(os.path.join(ROOT, f)) != h]
    changed += [f for f, h in freeze["sha256_data"].items() if sha(os.path.join(ROOT, f)) != h]
    if sha(os.path.join(ROOT, freeze["protocol_file"])) != freeze["protocol_sha256"]:
        changed.append(freeze["protocol_file"])
    if changed:
        raise SystemExit(f"REFUSING: protocol-frozen files changed since the freeze: {changed}")
    return freeze


def run_dir(prefix):
    found = sorted(glob.glob(os.path.join(ROOT, "output/runs", f"{prefix}_*")))
    if len(found) != 1:
        raise SystemExit(f"expected exactly one run folder for {prefix}, found {found}")
    return found[0]


def main():
    freeze = check_frozen()
    rows, scores = [], {}
    for h in CANDIDATES:
        rd = run_dir(f"etf-dip-lw-sel-h{h}")
        art = glob.glob(os.path.join(rd, "portfolio_runs", "*", "*"))[0]
        daily = pd.read_csv(os.path.join(art, "daily_returns.csv"), parse_dates=[0], index_col=0)
        cash_col = [c for c in daily.columns if c.endswith("(cash sleeve)")][0]
        m = json.load(open(os.path.join(art, "metrics.json")))
        assert m["settlement"] == "gfv_aware" and m["periods"]["Full period"]["Strategy"]["start"] >= SEL_START
        assert m["periods"]["Full period"]["Strategy"]["end"] <= SEL_END, "selection run reaches past 2014-12-31"
        s = excess_sharpe(daily["Strategy"], daily[cash_col])
        scores[h] = s
        eng = m["periods"]["Full period"]["Strategy"].get("sharpe_cash_reference")
        rows.append({"hold_sessions": h, "run_folder": os.path.basename(rd), "first_session": m["periods"]["Full period"]["Strategy"]["start"],
                     "last_session": m["periods"]["Full period"]["Strategy"]["end"], "net_sharpe_vs_cash": s,
                     "engine_sharpe_cash_reference": eng, "ledger_sha256": sha(os.path.join(art, "ledger.csv")),
                     "daily_returns_sha256": sha(os.path.join(art, "daily_returns.csv"))})
    selected, fb, why = choose(scores)
    table = pd.DataFrame(rows)
    table["selected"] = table.hold_sessions == selected
    os.makedirs(os.path.join(OUT, "selection"), exist_ok=True)
    table.to_csv(os.path.join(OUT, "selection/SELECTION_TABLE.csv"), index=False)
    result = {"selected_hold_sessions": int(selected), "fallback_used": bool(fb), "reason": why,
              "criterion": "net Sharpe vs cash benchmark = sqrt(252)*mean(excess)/std(excess, ddof=1); excess = strategy daily return - SHY/BIL cash-only account daily return (same engine, costs, settlement)",
              "tie_break": "exact tie -> shorter holding period", "undefined": "excluded; all undefined -> 5 sessions + flag",
              "selection_window": [SEL_START, SEL_END], "candidates": CANDIDATES, "scores": {str(k): v for k, v in scores.items()},
              "frozen_protocol_sha256": freeze["protocol_sha256"], "sha256_code_at_selection": freeze["sha256_code"],
              "selection_table_sha256": sha(os.path.join(OUT, "selection/SELECTION_TABLE.csv")),
              "note": "No price after 2014-12-31 existed in the inputs of these runs (truncated frozen set)."}
    json.dump(result, open(os.path.join(OUT, "selection/SELECTED_HOLD.json"), "w"), indent=1)
    print(table[["hold_sessions", "net_sharpe_vs_cash", "engine_sharpe_cash_reference", "selected"]].to_string(index=False))
    print(f"\nSELECTED hold = {selected} sessions ({why}){'  [FALLBACK]' if fb else ''}")


if __name__ == "__main__":
    main()
