"""Checks for the holding-period variants (custom_strategies/etf_dip_hold_variants.py), synthetic data only. The configured hold, not a fixed five, is tested."""

import importlib

import numpy as np
import pandas as pd
import pytest

from config import CONFIG
from helpers import target_weight_portfolio as twp
from tests.test_etf_dip_exit_settlement import COST, K, N, RISK, SESSIONS, _frame, _scenario, _wiggle

HOLDS = [2, 3, 5, 10, 20]


@pytest.fixture
def mods(monkeypatch):
    monkeypatch.setitem(CONFIG, "data_provider", "parquet")
    monkeypatch.setitem(CONFIG, "portfolio_settlement", "gfv_aware")
    monkeypatch.setitem(CONFIG, "initial_capital", 100000.0)
    monkeypatch.setitem(CONFIG, "start_date", str(SESSIONS[0].date()))
    import custom_strategies.etf_dip_mean_reversion as base
    import custom_strategies.etf_dip_sma_variants as sma
    import custom_strategies.etf_dip_hold_variants as hold
    base, sma, hold = importlib.reload(base), importlib.reload(sma), importlib.reload(hold)
    return base, sma, hold


def _w(hold, n, data):
    from helpers.registry import get_target_weight_strategies
    entry = get_target_weight_strategies()[hold.hold_name(n)]
    return next(v for k, v in entry.items() if callable(v))(data)


def _long_scenario(n_rows=80, drop_at=40, seed=3):
    """Quiet random walk with one sharp 3-session drop in QQQ at row `drop_at`, then a big rebound (far above any average)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2019-01-01", periods=n_rows)
    cl = {}
    for j, s in enumerate(["DIA", "IWM", "QQQ"]):
        cl[s] = 100 * np.cumprod(1 + rng.normal(0, 0.002, n_rows))
    q = cl["QQQ"].copy()
    q[drop_at:] *= 0.95
    q[drop_at + 1:] *= 1.0
    q[drop_at + 2:] *= 1.15                                    # a large rebound on holding day one
    cl["QQQ"] = q
    return pd.DataFrame(cl, index=idx)


@pytest.mark.parametrize("n", HOLDS)
def test_exit_signal_is_on_the_configured_holding_close_and_never_earlier(mods, n):
    base, _, _ = mods
    closes = _long_scenario()
    out = base.dip_signals(closes, sma_window=len(closes) + 1, max_hold=n)
    ex = out[out.state == "exit_signal"]
    assert len(ex) >= 1 and (ex.hold_day == n).all()
    first_entry = out.index[out.state == "entry_signal"][0]
    i = out.index.get_loc(first_entry)
    assert out.state.iat[i + n] == "exit_signal"            # entry session = i+1 = day one -> day n is row i+n
    assert (out.state.iloc[i + 1:i + n] == "holding").all()  # holds through the rebound; no SMA exit, stop or target
    assert list(out.hold_day.iloc[i + 1:i + n + 1]) == list(range(1, n + 1))


def test_hold5_equals_the_frozen_time_only_control(mods):
    _, sma, hold = mods
    data = _scenario()
    a = sma.variant_name(None)
    from helpers.registry import get_target_weight_strategies
    ent = get_target_weight_strategies()
    fa = next(v for k, v in ent[a].items() if callable(v))
    pd.testing.assert_frame_equal(fa(data), _w(hold, 5, data))


@pytest.mark.parametrize("n", HOLDS)
def test_no_new_entry_while_holding_or_on_the_exit_close(mods, n):
    base, _, _ = mods
    closes = _long_scenario(n_rows=140)
    out = base.dip_signals(closes, sma_window=len(closes) + 1, max_hold=n)
    held = False
    for i in range(len(out)):
        st = out.state.iat[i]
        if st == "entry_signal":
            assert not held
            held = True
        elif st == "exit_signal":
            assert held
            held = False
            assert out.state.iat[i] != "entry_signal"       # no re-entry on the exit-signal close


@pytest.mark.parametrize("n", HOLDS)
def test_causality_future_prices_do_not_change_earlier_signals(mods, n):
    base, _, _ = mods
    closes = _long_scenario(n_rows=120)
    a = base.dip_signals(closes, sma_window=len(closes) + 1, max_hold=n)
    pert = closes.copy()
    pert.iloc[70:] *= np.random.default_rng(9).uniform(0.8, 1.2, size=pert.iloc[70:].shape)
    b = base.dip_signals(pert, sma_window=len(pert) + 1, max_hold=n)
    pd.testing.assert_frame_equal(a.iloc[:70], b.iloc[:70])


@pytest.mark.parametrize("n", [2, 3, 5])
def test_engine_sells_at_the_open_after_the_configured_close_and_costs_once(mods, n):
    """End to end on the real engine: hold n -> BUY at the entry open, SELL at the open after the n-th holding close (unless shares are locked), 5 bps each side."""
    base, _, hold = mods
    data = _scenario()
    w = _w(hold, n, data)
    products = base.RISK_ETFS + [base.CASH_ETF]
    sess = w.index
    opens = pd.DataFrame({s: data[s]["Open"].reindex(sess) for s in products})
    closes = pd.DataFrame({s: data[s]["Close"].reindex(sess) for s in products})
    res = twp.simulate_target_weights(opens, closes, w[base.RISK_ETFS], base.RISK_ETFS, base.CASH_ETF, exposure=None, band=1.0, cost_bps=COST,
                                      settlement="gfv_aware", initial_capital=100000.0)
    f = res.fills
    buys = f[(f.Symbol.isin(base.RISK_ETFS)) & (f.Side == "BUY")]
    sells = f[(f.Symbol.isin(base.RISK_ETFS)) & (f.Side == "SELL")]
    assert len(buys) >= 1 and len(sells) >= 1
    for r in f.itertuples():
        assert abs(r.Cost - r.Notional * COST[r.Symbol] / 1e4) < 1e-9 * max(1, r.Notional)
    ex = w.index[w.state == "exit_signal"][0]
    first_sell = sells.sort_values("Date").Date.iloc[0]
    assert first_sell >= sess[sess.get_loc(ex) + 1]          # never before the open after the exit-signal close
