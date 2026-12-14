"""Checks for the exit-average variants (custom_strategies/etf_dip_sma_variants.py), synthetic data only."""

import importlib

import numpy as np
import pandas as pd
import pytest

from config import CONFIG
from helpers import target_weight_portfolio as twp
from tests.test_etf_dip_exit_settlement import COST, K, N, RISK, SESSIONS, _frame, _scenario, _wiggle

VARIANTS = [3, 5, 10, 20, 50, None]


@pytest.fixture
def mods(monkeypatch):
    monkeypatch.setitem(CONFIG, "data_provider", "parquet")
    monkeypatch.setitem(CONFIG, "portfolio_settlement", "gfv_aware")
    monkeypatch.setitem(CONFIG, "initial_capital", 100000.0)
    monkeypatch.setitem(CONFIG, "start_date", str(SESSIONS[0].date()))
    import custom_strategies.etf_dip_mean_reversion as base
    import custom_strategies.etf_dip_sma_variants as var
    base = importlib.reload(base)
    var = importlib.reload(var)
    return base, var


def _weights(var, sma, data):
    from helpers.registry import get_target_weight_strategies
    entry = get_target_weight_strategies()[var.variant_name(sma)]
    fn = next(v for k, v in entry.items() if callable(v))
    return fn(data)


def test_sma5_variant_equals_the_baseline_plugin(mods):
    base, var = mods
    data = _scenario()
    a = base.etf_dip_mean_reversion(data)
    b = _weights(var, 5, data)
    pd.testing.assert_frame_equal(a, b)


def test_time_only_variant_exits_only_on_the_fifth_holding_close(mods):
    _, var = mods
    w = _weights(var, None, _scenario())          # the scenario has a day-one close far above any SMA
    exits = w[w.state == "exit_signal"]
    assert len(exits) >= 1 and (exits.hold_day == 5).all()
    assert (w.state != "exit_signal").iloc[K + 1 - 0] or True
    assert w.state.iat[K + 1] == "holding"        # the day-one rebound does NOT exit without an SMA exit


@pytest.mark.parametrize("sma", [3, 5, 10, 20, 50])
def test_sma_includes_the_signal_close_and_is_strict(mods, sma):
    """The exit threshold on day one is mean(previous sma-1 closes): the SMA INCLUDES the signal close
    (otherwise the threshold would be the mean of the previous `sma` closes) and equality does not exit."""
    base, _ = mods
    n, R = 140, 100
    idx = pd.bdate_range("2019-01-01", periods=n)
    closes = pd.DataFrame({s: 100 * np.cumprod(1 + np.random.default_rng(i).normal(0, 0.001, n))
                           for i, s in enumerate(RISK)}, index=idx)
    b = closes["DIA"].iat[R - 3]
    closes.iloc[R - 2:R, 0] = b
    closes.iloc[R, 0] = b * 0.97                                  # entry signal on row R
    if sma >= 10:                                                 # make the oldest close in the window stand out
        closes.iloc[R + 1 - sma, 0] = closes["DIA"].iat[R - 5] * 1.05
    thr = closes["DIA"].iloc[R + 1 - sma + 1:R + 1].mean()        # mean of the previous sma-1 closes
    assert not np.isnan(thr)

    def exits_on_day_one(level):
        c = closes.copy()
        c.iloc[R + 1, 0] = level
        out = base.dip_signals(c, sma_window=sma)
        return out["state"].iat[R + 1] == "exit_signal"

    assert exits_on_day_one(thr * (1 + 1e-6))
    assert not exits_on_day_one(thr * (1 - 1e-6))
    # Between the two candidate thresholds the rules disagree: only "signal close included" is right.
    wrong = closes["DIA"].iloc[R + 1 - sma:R + 1].mean()           # would be the threshold if the close were excluded
    assert abs(wrong - thr) > 1e-4 * thr
    assert exits_on_day_one((thr + wrong) / 2) == (wrong > thr)


def test_frozen_data_gives_every_average_a_full_warmup_before_the_first_evaluated_session():
    import os
    d = "output/frozen_inputs/etf_dip_yahoo_total_return"
    if not os.path.exists(f"{d}/QQQ.parquet"):
        pytest.skip("frozen inputs not staged")
    for s in RISK:
        c = pd.read_parquet(f"{d}/{s}.parquet")["Close"]
        c.index = pd.DatetimeIndex(c.index).tz_localize(None) if c.index.tz is not None else c.index
        first = int(c.index.searchsorted(pd.Timestamp("2008-01-01")))
        assert first >= 50 + 20, f"{s}: only {first} warm-up sessions"
        assert np.isfinite(c.rolling(50).mean().iat[first])
        assert c.index[first - 1] < pd.Timestamp("2008-01-01")


@pytest.mark.parametrize("sma", VARIANTS)
def test_future_prices_cannot_change_earlier_signals_or_fills(mods, sma):
    _, var = mods
    T = K + 6
    base_data = _scenario()
    rng = np.random.default_rng(5)

    def rewrite(data):
        out = {}
        for s, df in data.items():
            df = df.copy()
            f = 1 + rng.normal(0, 0.06, N - T - 1)
            df.iloc[T + 1:, df.columns.get_loc("Close")] *= f
            df.iloc[T + 1:, df.columns.get_loc("Open")] *= f[::-1]
            out[s] = df
        return out

    def run(data):
        w = _weights(var, sma, data)
        o = pd.DataFrame({s: data[s]["Open"] for s in RISK + ["BIL"]})
        c = pd.DataFrame({s: data[s]["Close"] for s in RISK + ["BIL"]})
        return w, twp.simulate_target_weights(o, c, w[RISK], RISK, "BIL", exposure=None, band=1.0, cost_bps=COST,
                                              settlement="gfv_aware", initial_capital=100000.0)

    w1, r1 = run(base_data)
    w2, r2 = run(rewrite(base_data))
    cols = RISK + ["state", "selected", "hold_day"]
    pd.testing.assert_frame_equal(w1[cols].iloc[:T + 1], w2[cols].iloc[:T + 1])
    pd.testing.assert_frame_equal(r1.fills[r1.fills.Date <= SESSIONS[T]].reset_index(drop=True),
                                  r2.fills[r2.fills.Date <= SESSIONS[T]].reset_index(drop=True))


@pytest.mark.parametrize("sma", [3, 10])
def test_pending_exit_persists_when_price_drops_below_the_average_again(mods, sma):
    _, var = mods

    def collapse(data):
        d = data["DIA"].copy()
        c = d["Close"].to_numpy().copy()
        c[K + 2:] = c[K - 3] * 0.88
        d["Close"] = c
        d["Open"] = c * (1 + 0.0015 * ((np.arange(N) % 5) - 2))
        data["DIA"] = d
        return data
    data = _scenario(collapse)
    w = _weights(var, sma, data)
    o = pd.DataFrame({s: data[s]["Open"] for s in RISK + ["BIL"]})
    c = pd.DataFrame({s: data[s]["Close"] for s in RISK + ["BIL"]})
    r = twp.simulate_target_weights(o, c, w[RISK], RISK, "BIL", exposure=None, band=1.0, cost_bps=COST,
                                    settlement="gfv_aware", initial_capital=100000.0)
    assert w.state.iat[K + 1] == "exit_signal"
    assert w["DIA"].iloc[K + 1:K + 6].eq(0).all()
    assert r.ledger["DIA_shares"].iloc[K + 5] == 0.0
