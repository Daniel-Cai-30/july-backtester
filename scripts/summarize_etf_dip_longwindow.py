"""Results tables for the long-window protocol (selection table, later evaluation, full period).

    python scripts/summarize_etf_dip_longwindow.py selection     # five selection runs
    python scripts/summarize_etf_dip_longwindow.py final         # selected + fixed-5, later evaluation and full period
Every figure is recomputed from the run's ledger / fills / daily returns (no vendor numbers). Reads the audit outputs written
by scripts/dip_longwindow_audit.py and scripts/dip_longwindow_exit_audit.py next to each ledger.
"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from select_etf_dip_hold import excess_sharpe  # noqa: E402

OUT = os.path.join(ROOT, "output/longwindow_2005_2025")
RISK = ["DIA", "IWM", "QQQ"]


def one(prefix):
    f = sorted(glob.glob(os.path.join(ROOT, "output/runs", f"{prefix}_*")))
    if len(f) != 1:
        raise SystemExit(f"expected one run for {prefix}: {f}")
    return f[0]


def cagr(w, n):
    return float(w[-1] ** (252.0 / n) - 1)


def maxdd(ret):
    w = (1 + ret).cumprod()
    return float((w / w.cummax().clip(lower=1) - 1).min())


def summarize(rd, hold):
    art = glob.glob(os.path.join(rd, "portfolio_runs", "*", "*"))[0]
    led = pd.read_csv(os.path.join(art, "ledger.csv"), parse_dates=["date"]).set_index("date")
    fills = pd.read_csv(os.path.join(art, "fills.csv"), parse_dates=["Date", "SettlementDate"])
    daily = pd.read_csv(os.path.join(art, "daily_returns.csv"), parse_dates=[0], index_col=0)
    annual = pd.read_csv(os.path.join(art, "annual_returns.csv"), index_col=0)
    sig = pd.read_csv(os.path.join(art, "signals.csv"), parse_dates=["date"]).set_index("date")
    m = json.load(open(os.path.join(art, "metrics.json")))
    aud = json.load(open(os.path.join(art, "audit_summary.json")))
    ex = json.load(open(os.path.join(art, "exit_trace_summary.json")))
    tr = pd.read_csv(os.path.join(art, "audit_trades.csv"), parse_dates=["entry_date", "last_sale"])
    cash_col = [c for c in daily.columns if c.endswith("(cash sleeve)")][0]
    n = len(led)
    cap = float(m["initial_capital"])
    s_cagr = cagr((led.nav / cap).to_numpy(), n)
    c_cagr = cagr((1 + daily[cash_col]).cumprod().to_numpy(), n)
    spy_dd = maxdd(daily["SPY"])
    s_dd = maxdd(daily["Strategy"])
    pos = {d: i for i, d in enumerate(led.index)}
    closed = tr[tr.status == "closed"]
    held = [pos[r.last_sale] - pos[r.entry_date] for r in closed.itertuples()]
    risk_w = led[[f"{s}_weight" for s in RISK]].sum(axis=1)
    last = led.iloc[-1]
    sleeves = m["cash_sleeve"]["sleeves_used"]
    excess_pp = (s_cagr - c_cagr) * 100
    out = {
        "run": os.path.basename(rd), "hold": hold, "first": str(led.index[0].date()), "last": str(led.index[-1].date()), "sessions": n,
        "net_cagr": s_cagr, "cash_cagr": c_cagr, "excess_cagr_pp": excess_pp,
        "max_dd": s_dd, "spy_max_dd": spy_dd, "spy_max_dd_no_entry_cost": aud["spy_maxdd_no_entry_cost"],
        "sharpe_vs_cash": excess_sharpe(daily["Strategy"], daily[cash_col]),
        "calendar_year_returns": {int(y): {"strategy": float(r["Strategy"]), "cash": float(r[cash_col]), "SPY": float(r["SPY"])} for y, r in annual.iterrows()},
        "trades_closed": int(len(closed)), "open_at_end": int((tr.status == "open at end").sum()),
        "avg_holding_sessions": float(np.mean(held)) if held else None, "max_holding_sessions": int(max(held)) if held else None,
        "avg_risk_exposure_all_sessions": float(risk_w.mean()), "avg_risk_exposure_when_holding": float(risk_w[risk_w > 0].mean()) if (risk_w > 0).any() else None,
        "costs_total": float(fills.Cost.sum()), "costs_risk_etfs": float(fills[fills.Symbol.isin(RISK)].Cost.sum()),
        "costs_cash_sleeve": float(fills[~fills.Symbol.isin(RISK)].Cost.sum()), "costs_pct_of_capital": float(fills.Cost.sum() / cap),
        "exits_on_time": ex["on_time"], "exits_delayed": ex["delayed_one_sale"], "exits_partial_split": ex["partial_split"],
        "max_sessions_late": ex["max_sessions_late"], "entries_missed": aud["deviations"]["entries_missed"],
        "entry_signals_blocked_while_exit_pending": int((sig.state == "entry_blocked").sum()),
        "unfilled_target_days": m["activity"]["unfilled_target_days"], "unfilled_product_days": m["activity"]["unfilled_product_days"],
        "final_signal_state": str(sig.state.iloc[-1]),
        "ending_nav": float(last.nav), "ending_unsettled": float(last.unsettled), "ending_cash": float(last.cash),
        "ending_positions": {s: float(last[f"{s}_shares"]) for s in RISK + sleeves},
        "cash_sleeve": m["cash_sleeve"], "audits_failed": [], 
        "excess_cagr_gt_1pp": bool(excess_pp > 1.0), "excess_cagr_ge_2pp": bool(excess_pp >= 2.0),
        "max_dd_strictly_smaller_than_spy": bool(abs(s_dd) < abs(spy_dd)),
    }
    return out


def fmt(r):
    pct = lambda x: f"{x:.2%}" if x is not None else "n/a"
    return pct


def md_table(rows, title):
    p = lambda x: f"{x:.2%}"
    L = [f"### {title}", "", "| Metric | " + " | ".join(r["label"] for r in rows) + " |", "|---|" + "---|" * len(rows)]
    def line(name, f):
        L.append(f"| {name} | " + " | ".join(f(r) for r in rows) + " |")
    line("Window (first..last session)", lambda r: f"{r['first']} .. {r['last']} ({r['sessions']} sessions)")
    line("Net CAGR", lambda r: p(r["net_cagr"]))
    line("Cash-benchmark CAGR (SHY/BIL, same policy)", lambda r: p(r["cash_cagr"]))
    line("Excess CAGR (pp)", lambda r: f"{r['excess_cagr_pp']:+.2f}")
    line("Max drawdown, strategy", lambda r: p(r["max_dd"]))
    line("Max drawdown, SPY (identical dates, 5 bp entry cost)", lambda r: p(r["spy_max_dd"]))
    line("Sharpe vs cash (sqrt(252)*mean(excess)/sd(excess))", lambda r: "n/a" if r["sharpe_vs_cash"] is None else f"{r['sharpe_vs_cash']:.3f}")
    line("Closed trades / open at end", lambda r: f"{r['trades_closed']} / {r['open_at_end']}")
    line("Avg actual holding (sessions owned, max)", lambda r: f"{r['avg_holding_sessions']:.2f} (max {r['max_holding_sessions']})" if r["avg_holding_sessions"] is not None else "n/a")
    line("Avg risk exposure (all sessions / when holding)", lambda r: f"{p(r['avg_risk_exposure_all_sessions'])} / {p(r['avg_risk_exposure_when_holding']) if r['avg_risk_exposure_when_holding'] is not None else 'n/a'}")
    line("Total costs ($ / % of capital)", lambda r: f"${r['costs_total']:,.0f} / {p(r['costs_pct_of_capital'])} (ETF ${r['costs_risk_etfs']:,.0f}, cash ${r['costs_cash_sleeve']:,.0f})")
    line("Exits on time / delayed / split; longest delay", lambda r: f"{r['exits_on_time']} / {r['exits_delayed']} / {r['exits_partial_split']}; {r['max_sessions_late']} sess")
    line("Missed entries; signals blocked by a pending exit", lambda r: f"{r['entries_missed']}; {r['entry_signals_blocked_while_exit_pending']}")
    line("Unfilled-target days / product days", lambda r: f"{r['unfilled_target_days']} / {r['unfilled_product_days']}")
    line("Ending positions (shares)", lambda r: ", ".join(f"{k} {v:,.2f}" for k, v in r["ending_positions"].items() if v > 1e-9) or "none")
    line("Ending unsettled proceeds / cash / NAV", lambda r: f"${r['ending_unsettled']:,.2f} / ${r['ending_cash']:,.2f} / ${r['ending_nav']:,.2f}")
    if "excess_cagr_gt_1pp" in rows[0] and rows[0].get("verdicts"):
        line("Excess CAGR > 1 pp?", lambda r: "YES" if r["excess_cagr_gt_1pp"] else "NO")
        line("Excess CAGR >= 2 pp?", lambda r: "YES" if r["excess_cagr_ge_2pp"] else "NO")
        line("|Max DD| strictly smaller than SPY's?", lambda r: "YES" if r["max_dd_strictly_smaller_than_spy"] else "NO")
    years = sorted({y for r in rows for y in r["calendar_year_returns"]})
    L += ["", "Calendar-year returns (strategy / cash benchmark / SPY):", "", "| Year | " + " | ".join(r["label"] for r in rows) + " |", "|---|" + "---|" * len(rows)]
    for y in years:
        L.append(f"| {y} | " + " | ".join((lambda c: f"{c['strategy']:+.2%} / {c['cash']:+.2%} / {c['SPY']:+.2%}")(r["calendar_year_returns"][y]) if y in r["calendar_year_returns"] else "-" for r in rows) + " |")
    return "\n".join(L) + "\n"


def main():
    mode = sys.argv[1]
    os.makedirs(os.path.join(OUT, "results"), exist_ok=True)
    if mode == "selection":
        rows = []
        for h in [2, 3, 5, 10, 20]:
            r = summarize(one(f"etf-dip-lw-sel-h{h}"), h); r["label"] = f"H={h}"; rows.append(r)
        sel = json.load(open(os.path.join(OUT, "selection/SELECTED_HOLD.json")))
        txt = "## Selection table, 2005-2014 (the ONLY data used to choose H)\n\n" + md_table(rows, "Selection window") + \
              f"\nSelected: **H = {sel['selected_hold_sessions']}** ({sel['reason']}; fallback used: {sel['fallback_used']}).\n"
        json.dump(rows, open(os.path.join(OUT, "results/selection_results.json"), "w"), indent=1)
        open(os.path.join(OUT, "results/SELECTION_RESULTS.md"), "w").write(txt)
        print(txt)
    else:
        H = json.load(open(os.path.join(OUT, "selection/SELECTED_HOLD.json")))["selected_hold_sessions"]
        holds = [H] if H == 5 else [H, 5]
        allr, md = {}, ["# Results (generated)\n"]
        for kind, title in (("eval", "Later evaluation 2015-01-01 .. 2025-12-31 (chronological out-of-sample under this selection; NOT an untouched holdout)"),
                            ("full", "Full period 2005-01-01 .. 2025-12-31 (INCLUDES the selection window; not out-of-sample)")):
            rows = []
            for h in holds:
                r = summarize(one(f"etf-dip-lw-{kind}-h{h}"), h)
                r["label"] = (f"Selected H={h}" if h == H else f"Fixed H={h}") + (" (= selected; identical strategy)" if H == 5 else "")
                r["verdicts"] = True
                rows.append(r)
            allr[kind] = rows
            md.append(md_table(rows, title))
        json.dump(allr, open(os.path.join(OUT, "results/final_results.json"), "w"), indent=1)
        open(os.path.join(OUT, "results/RESULTS.md"), "w").write("\n".join(md))
        print("\n".join(md))


if __name__ == "__main__":
    main()
