"""Adaptive walk-forward test of the ETF dip strategy (2005-2025).

Inner layer: every refit, a track picks (hold H, dip threshold, dip lookback) by net Sharpe vs cash on its IS window
(last L months), among triples with >= MIN_TRADES entries in that window.
Outer layer: each month the track (IS length L, OOS step S) is chosen by its ACCUMULATED OOS Sharpe vs cash over ALL
months before the test month (not the latest OOS month), with a fixed switch margin.

Fast stand-alone simulator (not the engine): see ``simulate`` for the simplifications. Validate with --validate.
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "output/frozen_inputs/etf_dip_longwindow_full_2003_2025"
END = pd.Timestamp(sys.argv[sys.argv.index("--end") + 1]) if "--end" in sys.argv else None
OUT = ROOT / ("output/walkforward_etf_dip" + (f"_to_{END.year}" if END is not None else ""))
START = pd.Timestamp("2005-01-03")
BIL_TRANSITION = pd.Timestamp("2007-06-27")
RISK = ["DIA", "IWM", "QQQ"]                      # alphabetical (tie-break)
RISK_BPS, CASH_BPS = 5e-4, 2e-4
SIZE = 0.5
VOL_WINDOW = 20

HOLDS = [3, 5, 7, 10, 14]
THRESHOLDS = [-0.01, -0.015, -0.02, -0.03]
LOOKBACKS = [2, 3, 5]
IS_MONTHS = [3, 6, 12, 24, 36, None]              # None = expanding from 2005-01-03
STEPS = [1, 2, 3, 6]
MIN_TRADES = 10
SWITCH_MARGIN = 0.10                              # fixed in advance, not tuned
STARTUP_MONTHS = 12
DEFAULT_TRIPLE = (5, -0.02, 3)                    # (H, threshold, lookback)
DEFAULT_TRACK = (3, 1)                            # (L months, S months)
FIRST_OOS_MONTH = 3                               # month 0 = Jan 2005; first OOS month = Apr 2005 (3-month IS)


def load():
    d = {}
    for s in RISK + ["SHY", "BIL", "SPY"]:
        f = pd.read_parquet(DATA / f"{s}.parquet")
        f.index = pd.DatetimeIndex(f.index).tz_localize(None).normalize()
        d[s] = f if END is None else f[f.index <= END]
    idx = d["QQQ"].index
    o = pd.DataFrame({s: d[s]["Open"].reindex(idx) for s in RISK})
    c = pd.DataFrame({s: d[s]["Close"].reindex(idx) for s in RISK})
    shy = d["SHY"]["Close"].reindex(idx).pct_change()
    bil = d["BIL"]["Close"].reindex(idx).pct_change()
    cash = shy.where(idx < BIL_TRANSITION, bil)
    cash_cost = pd.Series(0.0, index=idx)
    cash_cost.loc[idx >= BIL_TRANSITION] = 0.0
    k = int(idx.searchsorted(BIL_TRANSITION))
    cash_cost.iloc[k] = 2 * CASH_BPS                  # one SHY->BIL switch
    spy = d["SPY"]["Close"].reindex(idx).pct_change()
    first = int(idx.searchsorted(START))
    return idx, o, c, cash, cash_cost, spy, first


def features(c, lb):
    ret = c / c.shift(lb) - 1
    vol = c.pct_change(fill_method=None).rolling(VOL_WINDOW).std(ddof=1)
    return ret.values, (ret / (vol * np.sqrt(lb))).values, vol.values


def simulate(H, thr, lb, o, c, cash, cash_cost, first, feat_cache):
    """Daily net returns of one continuous $1 account + entry flags.

    Simplifications vs the engine: no settlement/T+N lock (exits always complete at the next open), cash earns its
    close-to-close return on the pre-trade balance, costs: 5 bps risk fills, 2 bps cash-ETF notional traded.
    """
    if lb not in feat_cache:
        feat_cache[lb] = features(c, lb)
    ret_n, score, vol = feat_cache[lb]
    ov, cv = o.values, c.values
    cr = cash.fillna(0.0).values
    cc = cash_cost.values
    n = len(c)
    r = np.zeros(n)
    entries = np.zeros(n, dtype=bool)
    cash_val, shares, sym = 1.0, 0.0, -1
    pend_sym, entry_i, exit_at, entry_day = -1, -1, -1, -1
    prev_v = 1.0
    for i in range(first, n):
        if exit_at == i and sym >= 0:
            cash_val += shares * ov[i, sym] * (1 - RISK_BPS - CASH_BPS)
            shares, sym, exit_at = 0.0, -1, -1
        if entry_i == i and pend_sym >= 0:
            notional = SIZE * cash_val / (1 + RISK_BPS + CASH_BPS)
            shares = notional / ov[i, pend_sym]
            cash_val -= notional * (1 + RISK_BPS + CASH_BPS)
            sym, entry_day = pend_sym, i
            pend_sym, entry_i = -1, -1
            entries[i] = True
        cash_val *= (1 + cr[i]) * (1 - cc[i])
        v = cash_val + (shares * cv[i, sym] if sym >= 0 else 0.0)
        r[i] = v / prev_v - 1
        prev_v = v
        if sym >= 0:
            if exit_at < 0 and i - entry_day + 1 >= H:
                exit_at = i + 1
            continue
        if entry_i >= 0 or exit_at >= 0:
            continue
        best, bs = -1, np.inf
        for k in range(3):
            rr, ss, vv = ret_n[i, k], score[i, k], vol[i, k]
            if not (np.isfinite(rr) and np.isfinite(vv) and vv > 0 and np.isfinite(ss)):
                continue
            if rr <= thr and ss < bs:
                best, bs = k, ss
        if best >= 0 and i + 1 < n:
            pend_sym, entry_i = best, i + 1
    return r, entries


def sharpe(x):
    sd = x.std(ddof=1) if len(x) > 1 else 0.0
    return np.sqrt(252) * x.mean() / sd if sd > 0 else np.nan


def cagr(r, dates):
    yrs = (dates[-1] - dates[0]).days / 365.25
    return float(np.prod(1 + r) ** (1 / yrs) - 1)


def maxdd(r):
    nav = np.cumprod(1 + r)
    return float((nav / np.maximum.accumulate(nav) - 1).min())


def stats(r, dates, cash, spy, entries=None):
    cr = cash.reindex(dates).fillna(0.0).values
    sr = spy.reindex(dates).fillna(0.0).values
    out = {
        "cagr": cagr(r, dates), "cash_cagr": cagr(cr, dates), "spy_cagr": cagr(sr, dates),
        "maxdd": maxdd(r), "spy_maxdd": maxdd(sr), "sharpe_vs_cash": float(sharpe(r - cr)),
        "start": str(dates[0].date()), "end": str(dates[-1].date()),
    }
    out["excess_pp"] = 100 * (out["cagr"] - out["cash_cagr"])
    out["beats_cash_1pp"] = bool(out["excess_pp"] >= 1)
    out["beats_cash_2pp"] = bool(out["excess_pp"] >= 2)
    out["dd_smaller_than_spy"] = bool(abs(out["maxdd"]) < abs(out["spy_maxdd"]))
    if entries is not None:
        out["trades"] = int(entries.sum())
    return out


def validate():
    idx, o, c, cash, cc, spy, first = load()
    fc = {}
    dates = idx[first:]
    for H in (3, 5):
        r, e = simulate(H, -0.02, 3, o, c, cash, cc, first, fc)
        st = stats(r[first:], dates, cash, spy, e[first:])
        print(f"H={H}: CAGR {st['cagr']:.4%} cash {st['cash_cagr']:.4%} excess {st['excess_pp']:.2f}pp "
              f"maxDD {st['maxdd']:.2%} SPY {st['spy_maxdd']:.2%} trades {st['trades']}")
    print("engine reference: H=3 5.06% / H=5 4.80% / cash 1.49% / maxDD -16.5% / trades 453, 383")


def run():
    idx, o, c, cash, cc, spy, first = load()
    fc = {}
    triples = list(itertools.product(HOLDS, THRESHOLDS, LOOKBACKS))
    R, E = {}, {}
    cashv = cash.fillna(0.0).values
    for t in triples:
        r, e = simulate(t[0], t[1], t[2], o, c, cash, cc, first, fc)
        R[t] = r - cashv * (np.arange(len(r)) >= first)      # excess vs cash (cash leg identical for all)
        E[t] = np.concatenate([[0], np.cumsum(e)])
    RAW = {t: simulate(t[0], t[1], t[2], o, c, cash, cc, first, fc)[0] for t in triples}
    # month slices
    sess = idx[first:]
    ym = sess.year * 12 + sess.month
    keys = np.unique(ym)
    slices = []
    for k in keys:
        pos = np.where(ym == k)[0] + first
        slices.append((pos[0], pos[-1] + 1))
    nm = len(slices)
    tracks = [(L, S) for L in IS_MONTHS for S in STEPS]

    refit_cache = {}

    def pick(L, k, prev):
        """Triple chosen at OOS month k using the IS window = L months before k (None = expanding)."""
        key = (L, k)
        if key in refit_cache:
            return refit_cache[key] or prev
        a = slices[0][0] if L is None else slices[max(0, k - L)][0]
        b = slices[k][0]
        best, bs = None, -np.inf
        for t in triples:
            if E[t][b] - E[t][a] < MIN_TRADES:
                continue
            sc = sharpe(R[t][a:b])
            if np.isfinite(sc) and sc > bs:
                best, bs = t, sc
        refit_cache[key] = best
        return best or prev

    # per-track monthly choice and OOS excess accumulators
    cur = {tr: (DEFAULT_TRIPLE[1], DEFAULT_TRIPLE[0], DEFAULT_TRIPLE[2]) for tr in tracks}
    cur = {tr: (DEFAULT_TRIPLE[0], DEFAULT_TRIPLE[1], DEFAULT_TRIPLE[2]) for tr in tracks}
    acc = {tr: [0, 0.0, 0.0] for tr in tracks}               # n, sum, sumsq of OOS excess daily returns so far
    track_raw = {tr: [] for tr in tracks}
    track_dates = []
    rows, final_r, final_dates, final_entries = [], [], [], []
    incumbent = DEFAULT_TRACK

    def cum_sharpe(tr):
        n, s1, s2 = acc[tr]
        if n < 2:
            return np.nan
        m = s1 / n
        var = (s2 - n * m * m) / (n - 1)
        return np.sqrt(252) * m / np.sqrt(var) if var > 0 else np.nan

    for k in range(FIRST_OOS_MONTH, nm):
        a, b = slices[k]
        # outer decision uses ONLY accumulated OOS history of months FIRST_OOS_MONTH..k-1
        if k - FIRST_OOS_MONTH < STARTUP_MONTHS:
            chosen = DEFAULT_TRACK
        else:
            sc = {tr: cum_sharpe(tr) for tr in tracks}
            valid = {tr: v for tr, v in sc.items() if np.isfinite(v)}
            best = max(valid, key=valid.get) if valid else incumbent
            inc_sc = sc.get(incumbent, np.nan)
            chosen = best if (not np.isfinite(inc_sc) or valid.get(best, -np.inf) > inc_sc + SWITCH_MARGIN) else incumbent
        incumbent = chosen
        # inner refits and this month's returns for every track
        for tr in tracks:
            L, S = tr
            if (k - FIRST_OOS_MONTH) % S == 0:
                cur[tr] = pick(L, k, cur[tr])
            t = cur[tr]
            ex = R[t][a:b]
            acc[tr][0] += len(ex); acc[tr][1] += ex.sum(); acc[tr][2] += (ex * ex).sum()
            track_raw[tr].append(RAW[t][a:b])
        t = cur[chosen]
        final_r.append(RAW[t][a:b])
        final_dates.append(idx[a:b])
        final_entries.append(int(E[t][b] - E[t][a]))
        rows.append({"month": str(idx[a].to_period("M")), "L_months": "expanding" if chosen[0] is None else chosen[0],
                     "S_months": chosen[1], "H": t[0], "threshold": t[1], "lookback": t[2],
                     "outer_cum_sharpe_of_chosen": cum_sharpe(chosen)})
        track_dates.append(idx[a:b])

    dates = pd.DatetimeIndex(np.concatenate([d.values for d in final_dates]))
    rfin = np.concatenate(final_r)
    ent = np.array([sum(final_entries)])
    out = {"config": {"holds": HOLDS, "thresholds": THRESHOLDS, "lookbacks": LOOKBACKS, "is_months": [str(x) for x in IS_MONTHS],
                      "steps": STEPS, "min_trades": MIN_TRADES, "switch_margin": SWITCH_MARGIN,
                      "startup_months": STARTUP_MONTHS, "first_oos_month": "2005-04"}}
    out["adaptive_full_oos"] = stats(rfin, dates, cash, spy, ent)
    post = dates >= dates[0] + pd.DateOffset(months=STARTUP_MONTHS)
    out["adaptive_after_startup"] = stats(rfin[post], dates[post], cash, spy)
    if END is None:
        m15 = dates >= pd.Timestamp("2015-01-01")
        out["adaptive_2015_2025"] = stats(rfin[m15], dates[m15], cash, spy)
    # comparators over the identical dates
    dflt = np.concatenate([RAW[DEFAULT_TRIPLE][slices[k][0]:slices[k][1]] for k in range(FIRST_OOS_MONTH, nm)])
    out["fixed_default_H5_-2%_3d"] = stats(dflt, dates, cash, spy)
    trs = {}
    for tr in tracks:
        rr = np.concatenate(track_raw[tr])
        trs[f"L={tr[0]},S={tr[1]}"] = stats(rr, dates, cash, spy)
    out["tracks"] = trs
    best_hind = max(trs, key=lambda k: trs[k]["sharpe_vs_cash"])
    out["hindsight_best_track(label only, not tradable)"] = {best_hind: trs[best_hind]}
    ex = np.array([v["excess_pp"] for v in trs.values()])
    out["tracks_excess_pp_distribution"] = {"min": float(ex.min()), "median": float(np.median(ex)), "max": float(ex.max()),
                                            "share_ge_1pp": float((ex >= 1).mean())}
    df = pd.DataFrame(rows)
    out["chosen_counts"] = {c_: df[c_].astype(str).value_counts().to_dict() for c_ in ["L_months", "S_months", "H", "threshold", "lookback"]}
    out["switches"] = int((df[["L_months", "S_months"]].astype(str).agg("-".join, axis=1).ne(
        df[["L_months", "S_months"]].astype(str).agg("-".join, axis=1).shift())).sum() - 1)
    # parameters to use NEXT (after the last month), from the same accumulated rule
    sc = {tr: cum_sharpe(tr) for tr in tracks}
    valid = {tr: v for tr, v in sc.items() if np.isfinite(v)}
    best = max(valid, key=valid.get)
    nxt = best if valid[best] > sc[incumbent] + SWITCH_MARGIN else incumbent
    t_next = pick(nxt[0], nm, cur[nxt]) if (nm - FIRST_OOS_MONTH) % nxt[1] == 0 else cur[nxt]
    out["parameters_for_2026"] = {"L_months": nxt[0] if nxt[0] is not None else "expanding", "S_months": nxt[1],
                                  "H": t_next[0], "threshold": t_next[1], "lookback": t_next[2],
                                  "accumulated_oos_sharpe": float(sc[nxt])}
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "chosen_parameters_by_month.csv", index=False)
    pd.DataFrame(trs).T.to_csv(OUT / "tracks_summary.csv")
    eq = pd.Series(np.cumprod(1 + rfin), index=dates, name="adaptive_oos_nav")
    eq.to_csv(OUT / "adaptive_oos_equity.csv")
    (OUT / "results.json").write_text(json.dumps(out, indent=2, default=str))
    return out


if __name__ == "__main__":
    if "--validate" in sys.argv:
        validate()
    else:
        print(json.dumps(run(), indent=2, default=str))
