"""HOLDING-PERIOD COPY of dip_exit_settlement_audit_final.py: adds --hold N (originals untouched)."""
"""FINAL-TEST COPY of dip_exit_settlement_audit.py (original unchanged): costs from the run's metrics.json; a final-session entry signal that cannot fill is excluded from the one-exit-per-entry check."""
"""Trace every trade of an "ETF Dip Mean Reversion (BIL funded)" run through its exit execution.

For each trade it separates (1) the exit-signal date, (2) the earliest session each lot of the holding
may be sold (the engine's own gfv_aware ``FreeDate``), and (3) the actual fills, then checks:

  * every sale happens on/after the intended session (signal + 1) and never before a lot is free;
  * on every session from the intended one until the position is gone, the engine sold EVERYTHING
    that was free (no extra, arbitrary delay) and nothing that was locked;
  * every fill is at that session's actual open, with 5 bps of notional cost;
  * a new risk position never starts before the previous one is fully sold;
  * the holding age counts from the entry fill (signal hold_day), not from the delayed sale;
  * causality of the fill-aware query: simulating only the history up to day k reproduces the full
    run's ledger up to day k exactly.

Read-only apart from ``exit_trace.csv`` and ``exit_trace_summary.json`` next to the run's ledger.

    python scripts/dip_exit_settlement_audit.py output/runs/<run_id>
"""

import argparse
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dip_reversion_audit_hold as RA  # noqa: E402
from dip_reversion_audit_hold import CASH, COSTS_BPS, RISK, load_prices  # noqa: E402

CHECKS = []
REL = 1e-9


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--hold", type=int, default=5, help="configured holding period in session closes")
    ap.add_argument("--sma", default="5", help="exit SMA length (default 5), or 'none' for the time-only variant")
    args = ap.parse_args()
    HOLD = int(args.hold)
    sma_n = None if str(args.sma).lower() == "none" else int(args.sma)
    led_path = glob.glob(os.path.join(args.run_dir, "portfolio_runs", "*", "*", "ledger.csv"))
    assert len(led_path) == 1, led_path
    pdir = os.path.dirname(led_path[0])
    snap = json.load(open(os.path.join(args.run_dir, "config_snapshot.json")))
    metrics = json.load(open(os.path.join(pdir, "metrics.json")))
    led = pd.read_csv(led_path[0], parse_dates=["date"]).set_index("date")
    fills = pd.read_csv(os.path.join(pdir, "fills.csv"), parse_dates=["Date", "SettlementDate", "RestrictedUntil"])
    sig = pd.read_csv(os.path.join(pdir, "signals.csv"), parse_dates=["date"]).set_index("date")
    lots = pd.read_csv(os.path.join(pdir, "gfv_restricted_lots.csv"), parse_dates=["Date", "FreeDate"])
    sessions = led.index
    pos = {d: i for i, d in enumerate(sessions)}
    px = load_prices(snap)
    op = {s: px[s]["Open"].reindex(sessions) for s in RISK + [CASH]}
    cl = {s: px[s]["Close"].reindex(sessions) for s in RISK + [CASH]}
    sma5 = {s: (px[s]["Close"].rolling(sma_n).mean() if sma_n else px[s]["Close"] * np.nan).reindex(sessions) for s in RISK}
    COSTS_BPS.clear(); COSTS_BPS.update({k: float(v) for k, v in metrics["cost_bps"].items()})
    check("run used gfv_aware settlement", metrics["settlement"] == "gfv_aware", metrics["settlement"])

    entries = [(d, r["selected"]) for d, r in sig.iterrows() if r["state"] == "entry_signal"]
    exits = [(d, r["selected"], int(r["hold_day"])) for d, r in sig.iterrows() if r["state"] == "exit_signal"]
    last_s = sessions[-1]
    open_end = [d for d, _ in entries if d == last_s]          # a signal on the final close cannot fill: no later data is used (nothing from 2026)
    entries = [(d, s) for d, s in entries if d != last_s]
    ex_dates = {d for d, _, _ in exits}
    unmatched = [d for d, _ in entries if not any(x >= d for x in ex_dates)] if len(entries) != len(exits) else []
    last_row = led.iloc[-1]
    holds_at_end = bool(any(last_row[f"{s}_shares"] > 1e-9 for s in RISK))
    allowed = (len(entries) - len(exits) == 0) or (len(entries) - len(exits) == 1 and holds_at_end and len(unmatched) == 1)
    check("each entry signal has exactly one exit signal (a final-session signal that cannot fill is excluded; one position still open at the endpoint is allowed and reported)", allowed,
          f"{len(entries)} entries vs {len(exits)} exits; unfillable final-session signals: {len(open_end)}; open at endpoint: {holds_at_end}")

    rows, problems = [], []
    prev_end = None
    for (e_sig, sym), (x_sig, xsym, hold_day) in zip(entries, exits):
        entry_date = sessions[pos[e_sig] + 1]
        intended = sessions[pos[x_sig] + 1] if pos[x_sig] + 1 < len(sessions) else None
        if intended is None:
            continue
        buy = fills[(fills.Symbol == sym) & (fills.Side == "BUY") & (fills.Reason == "rebalance")
                    & (fills.Date == entry_date)]
        if len(buy) != 1 or xsym != sym:
            problems.append(f"{e_sig.date()} {sym}: entry fill count {len(buy)}")
            continue
        buy = buy.iloc[0]
        lot = lots[(lots.Symbol == sym) & (lots.Date == entry_date)]
        bought = float(buy.Shares)
        locked_total = float(lot.Shares.sum())
        free_all = lot.FreeDate.max() if len(lot) else entry_date
        sells = fills[(fills.Symbol == sym) & (fills.Side == "SELL") & (fills.Date >= intended)
                      & (fills.Date <= sessions[min(pos[intended] + 10, len(sessions) - 1)])].sort_values("Date")
        # --- walk each session from the intended one until the position is gone
        remaining, walk_ok, why = bought, True, []
        sold_by_date = sells.groupby("Date").Shares.sum().to_dict()
        d_i = pos[intended]
        end_date = None
        for k in range(d_i, min(d_i + 10, len(sessions))):
            d = sessions[k]
            still_locked = float(lot.Shares[lot.FreeDate > d].sum())
            can_sell = max(remaining - still_locked, 0.0)
            sold = float(sold_by_date.get(d, 0.0))
            if abs(sold - can_sell) > REL * bought:
                walk_ok = False
                why.append(f"{d.date()}: sold {sold:.6f} but {can_sell:.6f} were free")
            if sold > 0:
                why.append(f"{d.date()}: sold {sold:,.4f} (locked {still_locked:,.4f})")
            remaining -= sold
            if remaining <= 1e-9 * bought:
                end_date = d
                break
        if end_date is None:
            walk_ok = False
            why.append("position not closed within 10 sessions")
        if not walk_ok:
            problems.append(f"{x_sig.date()} {sym}: " + "; ".join(why))
        # --- prices and costs
        fok = True
        for _, f in sells[sells.Date <= (end_date or sessions[-1])].iterrows():
            fok &= abs(f.Price - op[sym].at[f.Date]) <= 1e-12 * f.Price
            fok &= abs(f.Cost - f.Notional * COSTS_BPS[sym] / 1e4) <= 1e-9 * max(f.Notional, 1.0)
        if not fok:
            problems.append(f"{x_sig.date()} {sym}: sell price/cost mismatch")
        # --- reason (re-derived from prices) and holding age (from the entry fill)
        day = pos[x_sig] - pos[entry_date] + 1
        trend = bool(cl[sym].at[x_sig] > sma5[sym].at[x_sig])
        reasons = ([f"close > {sma_n}-session SMA"] if trend else []) + ([f"{HOLD}th holding close"] if day >= HOLD else [])
        age_ok = day == hold_day and 1 <= day <= HOLD and (trend or day == HOLD)
        if not age_ok:
            problems.append(f"{x_sig.date()} {sym}: holding age {day} vs signal {hold_day}")
        # --- no overlap with the previous trade
        if prev_end is not None and not entry_date > prev_end:
            problems.append(f"{entry_date.date()} {sym}: entry on/before previous position's last sale {prev_end.date()}")
        prev_end = end_date
        n_sells = int((sells.Date <= (end_date or sessions[-1])).sum())
        delay = (pos[end_date] - d_i) if end_date is not None else None
        kind = "on time" if delay == 0 and n_sells == 1 else ("delayed" if n_sells == 1 else "partial (split)")
        rows.append({
            "Symbol": sym, "EntrySignal": e_sig.date(), "EntryFill": entry_date.date(),
            "EntryPrice": float(buy.Price), "Shares": bought,
            "FundedUnsettled": float(buy.UnsettledFunding or 0) / float(buy.Notional * (1 + COSTS_BPS[sym] / 1e4)),
            "LockedShares": locked_total, "RestrictedUntil": free_all.date() if len(lot) else "",
            "ExitSignal": x_sig.date(), "ExitReason": " + ".join(reasons), "HoldDayAtSignal": day,
            "IntendedExec": intended.date(), "LastSale": end_date.date() if end_date is not None else "",
            "Sales": n_sells, "SessionsLate": delay, "Kind": kind,
            "SaleDetail": "; ".join(f"{d.date()} {s:,.4f} sh @ {op[sym].at[d]:.4f}" for d, s in sold_by_date.items()
                                    if d <= (end_date or d)),
            "Why": "" if kind == "on time" else
                   f"{locked_total:,.2f} of {bought:,.2f} sh bought with unsettled BIL proceeds; lots free: "
                   + ", ".join(f"{r.Shares:,.2f} sh on {r.FreeDate.date()}" for r in lot.itertuples()),
        })
    tr = pd.DataFrame(rows)
    pending_end = [d for d, _, _ in exits if d == sessions[-1]]       # an exit signal on the final close executes at the next open, which is beyond the data (not used)
    check("every trade traced (an exit signal on the final session close has no later open in the data: it is reported as a pending exit, not traced)", len(tr) == len(exits) - len(pending_end),
          f"{len(tr)} of {len(exits)}; pending exit at the endpoint: {len(pending_end)}")
    check("sales: nothing sold before eligibility, everything free sold at the earliest open, "
          "actual open price, 5 bps cost, age from entry, no overlap", not problems, "; ".join(problems[:5]))
    check("unrestricted trades all executed at the normal next open",
          bool((tr[tr.LockedShares == 0].Kind == "on time").all()))
    check("only lock-affected trades were delayed or split",
          bool((tr[tr.Kind != "on time"].LockedShares > 0).all()))
    check("no trade delayed longer than its lock", bool(
        (pd.to_datetime(tr.LastSale)[tr.Kind != "on time"] <= pd.to_datetime(tr.RestrictedUntil)[tr.Kind != "on time"]).all()))

    # --- causality of the fill-aware query: engine on a prefix == the full run's prefix
    from helpers import target_weight_portfolio as twp
    targets = sig[RISK]
    opens = pd.DataFrame({s: op[s] for s in RISK + [CASH]})
    closes = pd.DataFrame({s: cl[s] for s in RISK + [CASH]})
    rng = np.random.default_rng(7)
    delayed_days = [pos[pd.Timestamp(d)] for d in tr[tr.Kind != "on time"].IntendedExec]
    ks = sorted(set(int(k) for k in rng.integers(30, len(sessions), 25)) | set(delayed_days[:10]) | {k + 1 for k in delayed_days[:10]})
    worst = 0.0
    for k in ks:
        res = twp.simulate_target_weights(opens.iloc[:k + 1], closes.iloc[:k + 1], targets.iloc[:k + 1], RISK, CASH,
                                          exposure=None, band=1.0, cost_bps=COSTS_BPS, settlement="gfv_aware",
                                          initial_capital=float(snap.get("initial_capital", 100000.0)))
        cols = [f"{s}_shares" for s in RISK + [CASH]] + ["nav", "cash", "unsettled"]
        diff = np.abs(res.ledger[cols].to_numpy() - led[cols].iloc[:k + 1].to_numpy()).max()
        worst = max(worst, float(diff))
    check("fill-aware query: a prefix-only engine run reproduces the full ledger prefix", worst <= 1e-9,
          f"{len(ks)} prefixes incl. every delayed-exit session; max abs diff {worst:.2e}")

    out_csv = os.path.join(pdir, "exit_trace.csv")
    tr.to_csv(out_csv, index=False)
    summary = {
        "trades": len(tr), "on_time": int((tr.Kind == "on time").sum()), "delayed_one_sale": int((tr.Kind == "delayed").sum()),
        "partial_split": int((tr.Kind == "partial (split)").sum()),
        "max_sessions_late": int(tr.SessionsLate.max()),
        "checks": [{"name": n, "ok": ok, "detail": d} for n, ok, d in CHECKS],
    }
    json.dump(summary, open(os.path.join(pdir, "exit_trace_summary.json"), "w"), indent=2)
    pd.set_option("display.width", 250, "display.max_colwidth", 140)
    for n, ok, d in CHECKS:
        print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if d else ""))
    print(f"\nexit timing: {summary['on_time']} on time, {summary['delayed_one_sale']} delayed (one sale), "
          f"{summary['partial_split']} split; longest delay {summary['max_sessions_late']} session(s)")
    print("\nunrestricted vs restricted exits:")
    print(tr.assign(Restricted=tr.LockedShares > 0).groupby("Restricted").Kind.value_counts().to_string())
    print(f"\nwrote {out_csv}")
    return 0 if all(ok for _, ok, _ in CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
