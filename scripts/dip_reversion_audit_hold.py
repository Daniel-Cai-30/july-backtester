"""HOLDING-PERIOD COPY of dip_reversion_audit_final.py: adds --hold N so the configured holding period replaces the hard-coded five sessions. Every other check is unchanged (originals untouched)."""
"""FINAL-TEST COPY of dip_reversion_audit.py, generalised only where the 2020-2025 test needs it (the original is unchanged and is what audited the earlier periods):
  * costs come from the run's own metrics.json (so the doubled-cost stress run is audited against ITS registered 10/4 bps, not 5/2)
  * settlement lag is checked against the run's dated settlement rules (T+2 before 2024-05-28, T+1 from it) instead of a fixed T+2
  * the SPY benchmark entry cost comes from metrics.json
  * a final-session entry signal that cannot fill (no 2026 data) is reported, not failed
Every other check is identical.
"""
"""Independent audit of an "ETF Dip Mean Reversion (BIL funded)" target-weight run.

Re-derives every signal from raw prices with a different method from the plugin
(explicit loops + numpy, not pandas rolling), then checks the engine's fills and
ledger against the written rules. Read-only: it writes ``audit_trades.csv`` and
``audit_summary.json`` next to the run's ledger.

    python scripts/dip_reversion_audit.py output/runs/<run_id>
"""

import argparse
import glob
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RISK = ["DIA", "IWM", "QQQ"]          # alphabetical = tie-break order
CASH = "BIL"
COSTS_BPS = {"DIA": 5.0, "IWM": 5.0, "QQQ": 5.0, "BIL": 2.0}
THRESH, LOOK, VOLW, SMAW, MAXHOLD, FRAC = -0.02, 3, 20, 5, 5, 0.5

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))


def load_prices(snapshot):
    from config import CONFIG
    from helpers.target_weight_runner import _naive_daily
    from services import get_data_service
    for key in ("data_provider", "parquet_data_dir", "price_adjustment"):   # read what the run read
        if key in snapshot:
            CONFIG[key] = snapshot[key]
    fetch = get_data_service()
    # Fetch EXACTLY the window the run fetched: Yahoo's adjusted prices move ~1e-6 when only the
    # request start changes, so a different window would not reproduce the run's prices.
    warm = max(int(snapshot.get("pit_warmup_days", 400) or 0), 60)
    start = (pd.Timestamp(snapshot["start_date"]) - pd.Timedelta(days=warm)).strftime("%Y-%m-%d")
    out = {}
    for s in RISK + [CASH, "SPY"]:
        out[s] = _naive_daily(fetch(s, start, snapshot["end_date"], CONFIG))
    return out


def independent_signals(px, sessions, held_at_close=None):
    """Loop-based re-implementation of the written rules. Returns (trades, per-date states)."""
    idx = px["QQQ"].index
    for s in RISK:
        idx = idx.union(px[s].index)
    close = {s: px[s]["Close"].reindex(idx).to_numpy(float) for s in RISK}
    pos0 = int(idx.searchsorted(sessions[0]))
    states, trades, held = {}, [], None
    for i in range(pos0, len(idx)):
        d = idx[i]
        if held is not None and i >= held["entry_i"]:
            day = i - held["entry_i"] + 1
            c = close[held["sym"]][i]
            sma = float(np.mean(close[held["sym"]][i - SMAW + 1:i + 1])) if SMAW else float("nan")
            above = bool(SMAW) and c > sma                      # SMAW None = time-only variant
            if above or day >= MAXHOLD:
                held.update(exit_signal=d, exit_day=day, reason=("close>SMA5" if above else f"{MAXHOLD}-session max"),
                            sma_cond=bool(above), time_cond=bool(day >= MAXHOLD),
                            exit_date=idx[i + 1] if i + 1 < len(idx) else None, sma=sma, exit_close=c)
                trades.append(held)
                states[d] = ("exit_signal", held["sym"])
                held = None
                continue
            states[d] = ("holding", held["sym"])
            continue
        best, best_score, best_ret = None, math.inf, None
        for s in RISK:                                           # alphabetical; strict < keeps earlier on tie
            c = close[s]
            if i < VOLW or not np.isfinite(c[i - VOLW:i + 1]).all():
                continue
            r3 = c[i] / c[i - LOOK] - 1
            rets = c[i - VOLW + 1:i + 1] / c[i - VOLW:i] - 1
            sd = float(np.std(rets, ddof=1))
            if sd <= 0 or not np.isfinite(sd) or r3 > THRESH:
                continue
            score = r3 / (sd * math.sqrt(3))
            if score < best_score:
                best, best_score, best_ret = s, score, r3
        if best is not None and held_at_close is not None and held_at_close.get(d, False):
            states[d] = ("entry_blocked", best)               # actual shares still held: no new entry
            continue
        if best is not None:
            held = {"sym": best, "signal_date": d, "entry_i": i + 1,
                    "entry_date": idx[i + 1] if i + 1 < len(idx) else None,
                    "dip_score": best_score, "ret3": best_ret}
            states[d] = ("entry_signal", best)
        else:
            states[d] = ("flat", "")
    if held is not None:
        held.update(exit_signal=None, exit_date=None, reason="open at end")
        trades.append(held)
    return trades, states


def cagr(wealth, n):
    return float(wealth[-1] ** (252.0 / n) - 1)


def maxdd(wealth):
    peak = np.maximum.accumulate(np.maximum(wealth, 1.0))
    return float((wealth / peak - 1).min())


def main():
    global SMAW, MAXHOLD
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--hold", type=int, default=5, help="configured holding period in session closes (entry session = day one)")
    ap.add_argument("--sma", default="5", help="exit SMA length (default 5), or 'none' for the time-only variant")
    args = ap.parse_args()
    SMAW = None if str(args.sma).lower() == "none" else int(args.sma)
    MAXHOLD = int(args.hold)
    led_path = glob.glob(os.path.join(args.run_dir, "portfolio_runs", "*", "*", "ledger.csv"))
    assert len(led_path) == 1, led_path
    pdir = os.path.dirname(led_path[0])
    snap = json.load(open(os.path.join(args.run_dir, "config_snapshot.json")))
    metrics = json.load(open(os.path.join(pdir, "metrics.json")))
    capital = float(snap.get("initial_capital", 100000.0))
    led = pd.read_csv(led_path[0], parse_dates=["date"]).set_index("date")
    fills = pd.read_csv(os.path.join(pdir, "fills.csv"), parse_dates=["Date", "SettlementDate", "RestrictedUntil"])
    sig = pd.read_csv(os.path.join(pdir, "signals.csv"), parse_dates=["date"]).set_index("date")
    lots = pd.read_csv(os.path.join(pdir, "gfv_restricted_lots.csv"), parse_dates=["Date", "FreeDate"])
    sessions = led.index
    n_all = len(sessions)
    px = load_prices(snap)
    op = {s: px[s]["Open"].reindex(sessions) for s in RISK + [CASH, "SPY"]}
    cl = {s: px[s]["Close"].reindex(sessions) for s in RISK + [CASH, "SPY"]}
    mode = metrics["settlement"]
    COSTS_BPS.clear(); COSTS_BPS.update({k: float(v) for k, v in metrics["cost_bps"].items()})
    RULES = sorted((pd.Timestamp(d), int(n)) for d, n in metrics["settlement_rules"])
    BENCH_BPS = float(metrics["benchmark_cost_bps"])

    # ---- 1. signals: independent derivation vs the plugin's signals.csv -------------------------------
    held_close = {d: bool(any(led.at[d, f'{s}_shares'] > 1e-9 for s in RISK)) for d in sessions}
    trades, states = independent_signals(px, sessions, held_close)
    blocked_ind = {d for d, (st, _) in states.items() if st == 'entry_blocked'}
    ind_entries = {t["signal_date"]: t["sym"] for t in trades}
    ind_exits = {t["exit_signal"] for t in trades if t["exit_signal"] is not None}
    plug_entries = {d: r["selected"] for d, r in sig.iterrows() if r["state"] == "entry_signal"}
    plug_exits = {d for d, r in sig.iterrows() if r["state"] == "exit_signal"}
    check("signals: entry dates and ETFs match an independent re-derivation", ind_entries == plug_entries,
          f"{len(ind_entries)} independent vs {len(plug_entries)} plugin")
    check("signals: exit-signal dates match", ind_exits == plug_exits, f"{len(ind_exits)} vs {len(plug_exits)}")
    plug_blocked = {d for d, r in sig.iterrows() if r["state"] == "entry_blocked"}
    check("signals: blocked-entry dates (old shares still held) match, using the ledger's actual shares",
          blocked_ind == plug_blocked, f"{len(blocked_ind)} vs {len(plug_blocked)}")
    dip_diff = max(abs(t["dip_score"] - sig.at[t["signal_date"], "dip_score"]) for t in trades)
    check("signals: dip_score matches to 1e-9", dip_diff < 1e-9, f"max diff {dip_diff:.2e}")

    # ---- 2. build actual trades from fills --------------------------------------------------------------
    rf = fills[fills.Symbol.isin(RISK)].sort_values(["Date", "Side"], ascending=[True, True])
    rows = []
    for t in trades:
        if t["entry_date"] is None or t["entry_date"] > sessions[-1]:
            rows.append(dict(t, status="signal after last open"))
            continue
        sym = t["sym"]
        buys = rf[(rf.Symbol == sym) & (rf.Side == "BUY") & (rf.Date == t["entry_date"])]
        row = dict(signal_date=t["signal_date"], sym=sym, intended_entry=t["entry_date"],
                   intended_exit=t["exit_date"], exit_signal=t["exit_signal"], reason=t["reason"],
                   exit_day=t.get("exit_day"), dip_score=t["dip_score"], ret3=t["ret3"])
        if buys.empty:
            row["status"] = "entry missed"
            rows.append(row)
            continue
        b = buys.iloc[0]
        e = t["entry_date"]
        after_open = sum(led.at[e, f"{s}_shares"] * op[s][e] for s in RISK + [CASH]) + led.at[e, "cash"] + led.at[e, "unsettled"]
        row.update(entry_date=e, entry_price=float(b.Price), entry_open_check=float(op[sym][e]),
                   shares=float(b.Shares), invested=float(b.Notional), entry_cost=float(b.Cost),
                   account_value_open=float(after_open), weight_at_open=float(b.Shares * b.Price / after_open),
                   unsettled_funding=float(b.UnsettledFunding))
        later = rf[(rf.Symbol == sym) & (rf.Side == "SELL") & (rf.Date > e - pd.Timedelta(days=0))]
        # sells belonging to this trade: from entry date until shares are back to zero
        sold, sells = 0.0, []
        for _, s in later.iterrows():
            if s.Date < e:
                continue
            if sold >= row["shares"] * (1 - 1e-9):
                break
            sells.append(s)
            sold += s.Shares
        if not sells or sold < row["shares"] * (1 - 1e-9):
            row["status"] = "open at end"
            rows.append(row)
            continue
        sd = pd.DataFrame(sells)
        row.update(status="closed", exit_dates=[str(x.date()) for x in sd.Date], n_sells=len(sd),
                   first_sale=sd.Date.iloc[0], last_sale=sd.Date.iloc[-1],
                   exit_price=float((sd.Shares * sd.Price).sum() / sd.Shares.sum()),
                   exit_cost=float(sd.Cost.sum()), proceeds=float(sd.NetCash.sum()),
                   cost_total=float(row["entry_cost"] + sd.Cost.sum()))
        row["net_pnl"] = float(row["proceeds"] - b.Notional - b.Cost)
        row["gross_pnl"] = row["net_pnl"] + row["cost_total"]
        row["net_ret_pct"] = row["net_pnl"] / (b.Notional + b.Cost)
        rows.append(row)
    T = pd.DataFrame(rows)
    closed = T[T.status == "closed"].copy()

    # ---- 3. fills vs the rules ---------------------------------------------------------------------------
    n_sig = len(trades)
    check("every signal that could fill has a BUY fill", (T.status != "entry missed").all(),
          f"{(T.status == 'entry missed').sum()} missed of {n_sig}")
    fb = T[T.status.isin(["closed", "open at end"])]
    check("BUY executes at the NEXT session's open (the signal close is never the fill)",
          (fb.entry_date > fb.signal_date).all() and ((fb.entry_date == fb.intended_entry)).all()
          and np.allclose(fb.entry_price, fb.entry_open_check, rtol=1e-12), "")
    cl_eq = [abs(r.entry_price - cl[r.sym][r.signal_date]) < 1e-12 for r in fb.itertuples()]
    check("no BUY price equals the signal-date close (would indicate same-bar fill)", not any(cl_eq),
          f"{sum(cl_eq)} coincidences")
    check("entry sized at 50% of account equity at the fill open, after this trade's own costs (tolerance 1e-5, about $1 on $100,000, scaled with the run's ETF cost bps)",
          (abs(fb.weight_at_open - FRAC) < 1e-5 * max(1.0, max(COSTS_BPS[x] for x in RISK) / 5.0)).all(), f"min {fb.weight_at_open.min():.6f} max {fb.weight_at_open.max():.6f}")
    nonfirst = closed[closed.first_sale.notna()]
    check("SELL price equals that session's open",
          all(np.isclose(s.Price, op[s.Symbol][s.Date], rtol=1e-12) for s in rf[rf.Side == "SELL"].itertuples()), "")

    # holding days actually held (closes owned) per closed trade
    def closes_held(r):
        pos = sessions.get_indexer([r.entry_date])[0]
        end = sessions.get_indexer([r.last_sale])[0]
        return end - pos
    closed["closes_held"] = closed.apply(closes_held, axis=1)
    undelayed = closed.closes_held <= closed.exit_day
    check(f"no trade is held through more than {MAXHOLD} session closes unless its exit was delayed by locked shares (those delays are verified by the next checks)",
          bool((closed.closes_held[undelayed] <= MAXHOLD).all()), f"max closes held among undelayed trades {int(closed.closes_held[undelayed].max())}; "
          f"{int((~undelayed).sum())} delayed exits (max {int(closed.closes_held.max())} closes held)")

    # one position, no resizing
    nrisk = sum((led[f"{s}_shares"] > 1e-9).astype(int) for s in RISK)
    check("never more than one risk ETF held at any close", nrisk.max() <= 1, f"max {int(nrisk.max())}")
    resized = 0
    for r in closed.itertuples():
        a = sessions.get_indexer([r.entry_date])[0]
        z = sessions.get_indexer([r.first_sale])[0]
        sh = led[f"{r.sym}_shares"].iloc[a:z]
        resized += int((sh.diff().abs().dropna() > 1e-9).sum())
    check("share count is constant from fill to first sale (no top-ups, trims, rebalancing)", resized == 0,
          f"{resized} changes")
    buys_per_trade = rf[rf.Side == "BUY"].shape[0]
    check("exactly one risk BUY per trade", buys_per_trade == len(fb), f"{buys_per_trade} buys vs {len(fb)} trades")

    # ---- 4. deviations from the intended timing (settlement-driven) ---------------------------------------
    delayed = closed[closed.first_sale != closed.intended_exit]
    split = closed[closed.n_sells > 1]
    ordered = closed.sort_values("entry_date")
    overlaps = 0
    prev_last = None
    ov_rows = []
    for r in ordered.itertuples():
        if prev_last is not None and r.entry_date <= prev_last:
            overlaps += 1
            ov_rows.append(str(r.entry_date.date()))
        prev_last = r.last_sale
    check("no new entry fills on/before the previous position is fully sold", overlaps == 0,
          f"{overlaps} overlaps at {ov_rows[:8]}")
    # Exits that did not run at the intended next open are expected under the cash-account rule; what must
    # hold is that EVERY one is explained by shares locked by unsettled funding, and nothing else.
    unexplained = []
    for r in pd.concat([delayed, split]).drop_duplicates("signal_date").itertuples():
        d0 = r.intended_exit
        locked = lots[(lots.Symbol == r.sym) & (lots.Date <= d0) & (lots.FreeDate > d0)]
        sold_d0 = rf[(rf.Symbol == r.sym) & (rf.Side == "SELL") & (rf.Date == d0)].Shares.sum()
        expect_d0 = max(r.shares - locked.Shares.sum(), 0.0)
        free_by = locked.FreeDate.max() if len(locked) else None
        ok = (len(locked) > 0 and abs(sold_d0 - expect_d0) <= 1e-6 * r.shares
              and r.last_sale >= locked.FreeDate.min() and r.last_sale <= sessions[min(sessions.get_indexer([free_by])[0] + 1, n_all - 1)])
        if not ok:
            unexplained.append(str(r.signal_date.date()))
    n_dev = len(pd.concat([delayed, split]).drop_duplicates("signal_date"))
    check("every delayed/split exit is explained by shares locked by unsettled funding (sold exactly the unlocked part at the intended open)",
          not unexplained, f"{n_dev - len(unexplained)} of {n_dev} explained; unexplained: {unexplained}")

    # ---- 5. fees, cash, settlement, distributions ------------------------------------------------------
    fee = fills.apply(lambda r: abs(r.Cost - r.Notional * COSTS_BPS[r.Symbol] / 1e4) < 1e-9 * max(1, r.Notional), axis=1)
    check(f"every fill cost equals notional x the run's registered bps ({dict(COSTS_BPS)}), charged once", fee.all(), "")
    check("fill costs sum to the ledger's cost column", np.isclose(fills.Cost.sum(), led.cost.sum(), rtol=1e-9),
          f"fills {fills.Cost.sum():.2f} ledger {led.cost.sum():.2f}")
    nav_re = sum(led[f"{s}_shares"] * cl[s] for s in RISK + [CASH]) + led.cash + led.unsettled
    check("NAV = shares x close + cash + unsettled every session", np.allclose(nav_re, led.nav, rtol=1e-10),
          f"max rel err {float((abs(nav_re / led.nav - 1)).max()):.2e}")
    check("cash never negative; no shorting", led.cash.min() >= -1e-9 and min(led[f'{s}_shares'].min() for s in RISK + [CASH]) >= -1e-12, "")
    spos = sessions.get_indexer(fills[fills.Side == "SELL"].Date)
    lag = sessions.get_indexer(fills[fills.Side == "SELL"].SettlementDate) - spos
    lag = lag[lag >= 0]
    sells_ = fills[(fills.Side == "SELL") & (fills.SettlementDate <= sessions[-1])].copy(); n_after_end = int(((fills.Side == "SELL") & (fills.SettlementDate > sessions[-1])).sum()); sells_["lag"] = sessions.get_indexer(sells_.SettlementDate) - sessions.get_indexer(sells_.Date)
    req = sells_.Date.map(lambda d: [n for s0, n in RULES if d >= s0][-1])
    check("SELL proceeds settle >= the dated rule (T+2 before 2024-05-28, T+1 from it; +holidays)", bool((sells_.lag >= req).all()),
          f"lags before the rule change {sorted(set(sells_.lag[sells_.Date < pd.Timestamp('2024-05-28')].tolist()))}, from it {sorted(set(sells_.lag[sells_.Date >= pd.Timestamp('2024-05-28')].tolist()))}; sales {len(sells_)}; {n_after_end} sale(s) settle after the endpoint and are not checked (no later data used)")
    locked_viol = 0
    for r in rf[rf.Side == "SELL"].itertuples():
        lk = lots[(lots.Symbol == r.Symbol) & (lots.FreeDate > r.Date) & (lots.Date < r.Date)].Shares.sum()
        prev = sessions.get_indexer([r.Date])[0] - 1
        held_before = led[f"{r.Symbol}_shares"].iloc[prev]
        if r.Shares > held_before - lk + 1e-6:
            locked_viol += 1
    check("no sale of shares still locked by unsettled funding (no good-faith violation)", locked_viol == 0, f"{locked_viol}")
    src = "live yahoo (auto_adjust=True)" if snap.get("data_provider") == "yahoo" else ""
    mpath = os.path.join(snap.get("parquet_data_dir", ""), "manifest.json")
    if os.path.exists(mpath):
        src = json.load(open(mpath)).get("source", "")
    check("distributions: prices are Yahoo total-return (frozen manifest / live yahoo); engine adds no cash interest",
          metrics["validation"]["cash_interest_added"] is False and "auto_adjust=True" in src, f"price_basis={metrics['price_basis']}; {src}")

    # ---- 6. headline numbers, recomputed independently ---------------------------------------------------
    n = len(sessions)
    wealth = (led.nav / capital).to_numpy()
    strat_cagr, strat_dd = cagr(wealth, n), maxdd(wealth)
    bil_w = (cl[CASH] / op[CASH].iloc[0] / (1 + COSTS_BPS[CASH] / 1e4)).to_numpy()
    spy_w = (cl["SPY"] / op["SPY"].iloc[0] / (1 + BENCH_BPS / 1e4)).to_numpy()
    spy_w_nocost = (cl["SPY"] / op["SPY"].iloc[0]).to_numpy()
    mfull = metrics["periods"]["Full period"]
    rep = lambda k: mfull[k]["cagr"]
    keys = list(mfull)
    bil_key = [k for k in keys if k.startswith("BIL")][0]
    spy_key = "SPY"
    check("strategy CAGR/maxDD match the engine's metrics.json", abs(strat_cagr - rep("Strategy")) < 1e-9
          and abs(strat_dd - mfull["Strategy"]["max_drawdown"]) < 1e-9, f"{strat_cagr:.6f} vs {rep('Strategy'):.6f}")
    check("BIL CAGR matches the engine's BIL buy-and-hold",
          abs(cagr(bil_w, n) - mfull[bil_key]["cagr"]) < 1e-6, f"{cagr(bil_w, n):.6f} vs {mfull[bil_key]['cagr']:.6f}")
    check("SPY maxDD matches the engine's SPY buy-and-hold",
          abs(maxdd(spy_w) - mfull[spy_key]["max_drawdown"]) < 1e-6, f"{maxdd(spy_w):.6f} vs {mfull[spy_key]['max_drawdown']:.6f}")

    risk_w = led[[f"{s}_weight" for s in RISK]].sum(axis=1)
    pos_days = nrisk > 0
    wins, losses = closed[closed.net_pnl > 0], closed[closed.net_pnl <= 0]
    summary = {
        "settlement_mode": mode,
        "sessions": n, "first_session": str(sessions[0].date()), "last_session": str(sessions[-1].date()),
        "strategy_cagr": strat_cagr, "bil_cagr": cagr(bil_w, n), "diff_pp": (strat_cagr - cagr(bil_w, n)) * 100,
        "strategy_maxdd": strat_dd, "spy_maxdd": maxdd(spy_w), "spy_maxdd_no_entry_cost": maxdd(spy_w_nocost),
        "spy_cagr": cagr(spy_w, n),
        "engine_cagr_by_mode": {k: v["cagr"] for k, v in mfull.items()},
        "trades_signalled": n_sig, "trades_closed": int(len(closed)), "open_at_end": int((T.status == "open at end").sum()),
        "avg_win_usd": float(wins.net_pnl.mean()), "avg_win_pct": float(wins.net_ret_pct.mean()),
        "avg_loss_usd": float(losses.net_pnl.mean()), "avg_loss_pct": float(losses.net_ret_pct.mean()),
        "win_rate": float(len(wins) / len(closed)), "n_wins": int(len(wins)), "n_losses": int(len(losses)),
        "total_costs_all": float(fills.Cost.sum()),
        "total_costs_etf": float(fills[fills.Symbol.isin(RISK)].Cost.sum()),
        "total_costs_bil": float(fills[fills.Symbol == CASH].Cost.sum()),
        "avg_pct_in_risk_etfs_all_sessions": float(risk_w.mean()),
        "avg_pct_in_risk_etfs_when_holding": float(risk_w[pos_days].mean()),
        "pct_sessions_holding": float(pos_days.mean()),
        "final_nav": float(led.nav.iloc[-1]),
        "deviations": {"delayed_exits": int(len(delayed)), "split_exits": int(len(split)), "overlaps": overlaps,
                       "entries_missed": int((T.status == 'entry missed').sum())},
    }
    T.drop(columns=["exit_dates"], errors="ignore").to_csv(os.path.join(pdir, "audit_trades.csv"), index=False)
    json.dump(summary, open(os.path.join(pdir, "audit_summary.json"), "w"), indent=1, default=str)

    print("=" * 100)
    print(f"AUDIT of {args.run_dir}   (headline settlement mode: {mode})")
    print("=" * 100)
    for name, ok, detail in CHECKS:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"   ({detail})" if detail else ""))
    print("-" * 100)
    print(json.dumps({k: v for k, v in summary.items() if k != "engine_cagr_by_mode"}, indent=1, default=str))
    print("engine CAGR by series:", {k: round(v, 5) for k, v in summary["engine_cagr_by_mode"].items()})
    if len(delayed) or len(split):
        print("-" * 100)
        print("Trades whose exit did not execute at the intended next open:")
        cols = ["signal_date", "sym", "entry_date", "exit_signal", "intended_exit", "exit_dates", "n_sells"]
        print(pd.concat([delayed, split]).drop_duplicates("signal_date")[cols].to_string(index=False))
    show = ["signal_date", "sym", "ret3", "dip_score", "entry_date", "entry_price", "account_value_open", "invested",
            "first_sale", "last_sale", "exit_price", "reason", "gross_pnl", "cost_total", "net_pnl", "net_ret_pct"]
    clean = closed[(closed.first_sale == closed.intended_exit) & (closed.n_sells == 1)].reset_index(drop=True)
    pick = sorted(set(np.linspace(0, len(clean) - 1, 5).round().astype(int)))
    print("-" * 100)
    print("FIVE EXAMPLE TRADES (evenly spaced through the clean trades; costs = ETF entry + exit only)")
    for k in pick:
        r = clean.loc[k]
        print(f"\n  signal {r.signal_date.date()}  {r.sym}  3-day return {r.ret3:+.2%}  dip_score {r.dip_score:.3f}"
              f"\n    entry  {r.entry_date.date()} @ {r.entry_price:,.4f}   account value at fill open ${r.account_value_open:,.2f}"
              f"   invested ${r.invested:,.2f} ({r.weight_at_open:.4%} of account)   shares {r.shares:,.4f}"
              f"\n    exit   {r.last_sale.date()} @ {r.exit_price:,.4f}   reason: {r.reason}  (signal {r.exit_signal.date()}, holding day {int(r.exit_day)})"
              f"\n    gross ${r.gross_pnl:+,.2f}   costs ${r.cost_total:,.2f}   net ${r.net_pnl:+,.2f} ({r.net_ret_pct:+.3%})")
    if len(delayed) or len(split):
        r = split.iloc[0] if len(split) else delayed.iloc[0]
        print("\n  SETTLEMENT-DELAYED EXAMPLE (exit did not run at the intended open):")
        print(f"    signal {r.signal_date.date()} {r.sym}; bought {r.entry_date.date()} ${r.invested:,.2f}; exit signal {r.exit_signal.date()}; "
              f"intended sale {r.intended_exit.date()}; actual sale dates {r.exit_dates}; net ${r.net_pnl:+,.2f}")
    return 0 if all(ok for _, ok, _ in CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
