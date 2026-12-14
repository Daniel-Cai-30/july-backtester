"""Exit-execution audit for the ETF dip strategy under ``portfolio_settlement = gfv_aware``.

Synthetic prices through the REAL plugin (including its engine-backed fill query) and the REAL
engine (``simulate_target_weights``). Nothing here re-implements settlement rules: eligibility
comes from the engine's own ``result.restrictions`` (the lots it will not let the strategy sell).

Vocabulary used in the assertions:
  signal date      close on which the exit rule fires (plugin ``state == "exit_signal"``)
  intended date    the next session (a close decision executes at the following open)
  eligible date    first session the shares are free of a settlement lock (lot ``FreeDate``)
  execution date   the session the engine actually sold on
"""

import importlib

import numpy as np
import pandas as pd
import pytest

from config import CONFIG
from helpers import target_weight_portfolio as twp
from helpers.registry import get_target_weight_strategies

RISK = ["DIA", "IWM", "QQQ"]
COST = {"DIA": 5.0, "IWM": 5.0, "QQQ": 5.0, "BIL": 2.0}
SESSIONS = twp.xnys_sessions("2020-03-02", "2020-06-30")
N = len(SESSIONS)
K = 40                                    # row of the first dip (warm-up of 40 sessions)


def _wiggle(seed, n=N):
    rng = np.random.default_rng(seed)
    return 100 * np.cumprod(1 + rng.normal(0, 0.001, n))


def _frame(close, open_=None):
    close = np.asarray(close, float)
    if open_ is None:       # a different open every session so a wrong fill date changes the price
        open_ = close * (1 + 0.0015 * ((np.arange(len(close)) % 5) - 2))
    return pd.DataFrame({"Open": open_, "Close": close}, index=SESSIONS)


def _scenario(extra=None):
    """DIA dips at row K, rebounds above its SMA on row K+1 (a day-one exit);
    IWM dips at row K+2 and stays down (a rival candidate while DIA is still held)."""
    dia, iwm, qqq = _wiggle(1), _wiggle(2), _wiggle(3)
    base = dia[K - 3]
    dia[K - 2:K] = base
    dia[K] = base * 0.97                  # 3-day return -3% on the signal row only
    dia[K + 1:] = base * 1.06             # close[K+1] is far above the 5-session SMA -> exit signal
    pre = iwm[K - 1]
    iwm[K - 1:K + 2] = pre
    iwm[K + 2:] = pre * 0.96              # 3-day return -4% at K+2, K+3, K+4
    for seq in (iwm,):
        seq[K + 2:] = seq[K + 2] * (1 + 0.0005 * np.arange(N - K - 2))
    data = {"DIA": _frame(dia), "IWM": _frame(iwm), "QQQ": _frame(qqq), "BIL": _frame(np.full(N, 90.0))}
    if extra:
        data = extra(data)
    return data


@pytest.fixture
def plugin(monkeypatch):
    monkeypatch.setitem(CONFIG, "data_provider", "parquet")
    monkeypatch.setitem(CONFIG, "portfolio_settlement", "gfv_aware")
    monkeypatch.setitem(CONFIG, "initial_capital", 100000.0)
    monkeypatch.setitem(CONFIG, "start_date", str(SESSIONS[0].date()))
    import custom_strategies.etf_dip_mean_reversion as mod
    mod = importlib.reload(mod)
    assert mod.STRATEGY_NAME in get_target_weight_strategies()
    return mod


def _run(plugin, data, settlement="gfv_aware"):
    w = plugin.etf_dip_mean_reversion(data)
    opens = pd.DataFrame({s: data[s]["Open"] for s in RISK + ["BIL"]})
    closes = pd.DataFrame({s: data[s]["Close"] for s in RISK + ["BIL"]})
    res = twp.simulate_target_weights(opens, closes, w[RISK], RISK, "BIL", exposure=None, band=1.0,
                                      cost_bps=COST, settlement=settlement, initial_capital=100000.0)
    return w, res, opens


def _sells(res, sym):
    f = res.fills
    return f[(f["Symbol"] == sym) & (f["Side"] == "SELL")].reset_index(drop=True)


def _buys(res, sym):
    f = res.fills
    return f[(f["Symbol"] == sym) & (f["Side"] == "BUY") & (f["Reason"] == "rebalance")].reset_index(drop=True)


def _lots(res, sym):
    r = res.restrictions
    return r[r["Symbol"] == sym].reset_index(drop=True)


# ------------------------------------------------------------------------------------------------
def test_scenario_has_the_intended_shape(plugin):
    w, res, _ = _run(plugin, _scenario())
    assert w["state"].iat[K] == "entry_signal" and w["selected"].iat[K] == "DIA"
    assert w["state"].iat[K + 1] == "exit_signal" and w["hold_day"].iat[K + 1] == 1


def test_1_unrestricted_exit_executes_at_the_normal_next_open(plugin):
    """Under `immediate` nothing is locked, so a signal at close t is sold in full at open t+1."""
    w, res, opens = _run(plugin, _scenario(), settlement="immediate")
    sells = _sells(res, "DIA")
    assert list(sells["Date"]) == [SESSIONS[K + 2]]                    # signal K+1 -> intended K+2
    assert sells["Price"].iat[0] == opens["DIA"].iat[K + 2]
    assert res.ledger["DIA_shares"].iat[K + 2] == 0.0


def test_1b_shares_funded_by_settled_cash_are_not_delayed(plugin):
    """Only the receivable-funded part of a purchase is locked. A purchase funded wholly by settled
    cash has no lock, so its exit still happens at the normal next open under gfv_aware."""
    targets = pd.DataFrame(0.0, index=SESSIONS, columns=RISK)
    # settle the opening BIL purchase (session 0 is a settled-cash buy), then buy DIA from a SALE of BIL
    # twice over so the first lot is free by the time of the exit decision
    targets.iloc[10:13, 0] = 0.5          # decided rows 10..12 -> held from open 11
    targets.iloc[13:, 0] = 0.0            # exit decided at close 13 -> intended open 14
    opens = pd.DataFrame({s: _frame(_wiggle(i))["Open"] for i, s in enumerate(RISK + ["BIL"])})
    closes = pd.DataFrame({s: _frame(_wiggle(i))["Close"] for i, s in enumerate(RISK + ["BIL"])})
    res = twp.simulate_target_weights(opens, closes, targets, RISK, "BIL", exposure=None, band=1.0,
                                      cost_bps=COST, settlement="gfv_aware", initial_capital=100000.0)
    lots = _lots(res, "DIA")
    sells = _sells(res, "DIA")
    assert not lots.empty
    free = lots["FreeDate"].max()
    assert free <= SESSIONS[14], "the lock must have expired by the intended session for this test"
    assert list(sells["Date"]) == [SESSIONS[14]]                       # intended open, no extra delay


def test_2_and_3_restricted_exit_waits_for_eligibility_and_uses_the_later_open(plugin):
    """A day-one exit of shares bought with unsettled BIL proceeds cannot be sold at the intended open;
    it is sold at the first session the lot is free, at THAT session's open price."""
    w, res, opens = _run(plugin, _scenario())
    buy = _buys(res, "DIA")
    assert list(buy["Date"]) == [SESSIONS[K + 1]]
    lots = _lots(res, "DIA")
    free = lots["FreeDate"].max()
    intended = SESSIONS[K + 2]
    assert free > intended, "scenario must lock the shares past the intended session"
    sells = _sells(res, "DIA")
    assert (sells["Date"] >= free).all()                                # 2: never before eligibility
    assert res.ledger["DIA_shares"].loc[intended] > 0                   # still held at the intended open
    assert list(sells["Date"]) == [free]                                # earliest permitted, no extra day
    for d, p in zip(sells["Date"], sells["Price"]):                     # 3: the actual (later) open
        assert p == opens["DIA"].loc[d]
    assert opens["DIA"].loc[free] != opens["DIA"].loc[intended], "the two opens must differ for this test"
    assert sells["Price"].iat[0] != opens["DIA"].loc[intended]
    assert res.ledger["DIA_shares"].loc[free] == 0.0
    cost = sells["Notional"] * COST["DIA"] / 10000
    assert np.allclose(sells["Cost"], cost)                             # configured cost on the real fill


def test_pending_exit_is_not_cancelled_when_price_falls_back_below_the_sma(plugin):
    """After the day-one signal the price collapses under its 5-day average. The exit request is
    still pending, so the plugin keeps the target at zero and the shares are still sold."""
    def collapse(data):
        d = data["DIA"].copy()
        base = d["Close"].iat[K - 3]
        d.loc[SESSIONS[K + 2:], "Close"] = base * 0.90                  # far below the SMA from K+2 on
        d["Open"] = d["Close"] * (1 + 0.0015 * ((np.arange(N) % 5) - 2))
        data["DIA"] = d
        return data
    w, res, _ = _run(plugin, _scenario(collapse))
    assert w["DIA"].iloc[K + 1:K + 8].eq(0.0).all()
    assert res.ledger["DIA_shares"].iloc[K + 5] == 0.0
    assert not _sells(res, "DIA").empty


def test_4_partial_exit_keeps_the_remainder_pending_until_it_is_sold(plugin):
    """Proceeds of an earlier ETF sale are settled cash by the time of the next entry, so the next
    purchase is part settled cash (free) and part unsettled BIL proceeds (locked). Its exit sells the
    free part at the intended open and the rest the first session the lot is free."""
    index = SESSIONS
    targets = pd.DataFrame(0.0, index=index, columns=RISK)
    targets.iloc[3:5, 0] = 0.3            # DIA 30%: decided closes 3-4, held from open 4, sold at open 6 (settles open 8)
    targets.iloc[7, 1] = 0.5              # IWM 50% decided at close 7, bought at open 8, exit decided at close 8
    # open 8: 30% of NAV is settled cash (the DIA sale), the other 20% must come from unsettled BIL proceeds
    opens = pd.DataFrame({s: _frame(_wiggle(i))["Open"] for i, s in enumerate(RISK + ["BIL"])})
    closes = pd.DataFrame({s: _frame(_wiggle(i))["Close"] for i, s in enumerate(RISK + ["BIL"])})
    res = twp.simulate_target_weights(opens, closes, targets, RISK, "BIL", exposure=None, band=1.0,
                                      cost_bps=COST, settlement="gfv_aware", initial_capital=100000.0)
    buy = _buys(res, "IWM")
    assert list(buy["Date"]) == [SESSIONS[8]]
    assert 0 < buy["UnsettledFunding"].iat[0] < buy["Notional"].iat[0], "part settled cash, part unsettled"
    lots = _lots(res, "IWM")
    locked_shares = lots["Shares"].sum()
    bought = buy["Shares"].iat[0]
    assert 0 < locked_shares < bought, "scenario must produce a part-locked purchase"
    intended = SESSIONS[9]
    sells = _sells(res, "IWM")
    assert len(sells) == 2, "free part first, remainder when its lot frees"
    assert sells["Date"].iat[0] == intended
    assert sells["Shares"].iat[0] == pytest.approx(bought - locked_shares, rel=1e-9)
    assert sells["Date"].iat[1] == lots["FreeDate"].max() > intended
    assert sells["Shares"].sum() == pytest.approx(bought, rel=1e-12)
    ledger = res.ledger["IWM_shares"]
    assert ledger.loc[intended] == pytest.approx(locked_shares, rel=1e-9)  # remainder stayed pending
    assert ledger.loc[sells["Date"].iat[1]] == 0.0


def test_5_new_entry_cannot_overlap_an_unfinished_exit(plugin):
    """IWM qualifies while the DIA exit is still pending. The plugin must not buy it until the DIA
    shares are completely gone (it asks the real engine whether shares are still held)."""
    w, res, _ = _run(plugin, _scenario())
    dia_done = _sells(res, "DIA")["Date"].max()
    assert w["state"].iat[K + 2] == "entry_blocked" and w["selected"].iat[K + 2] == "IWM"
    iwm_buys = _buys(res, "IWM")
    assert len(iwm_buys) == 1
    assert iwm_buys["Date"].iat[0] > dia_done                           # never the same open, never before
    ledger = res.ledger
    both = (ledger["DIA_shares"] > 1e-9) & ((ledger["IWM_shares"] > 1e-9) | (ledger["QQQ_shares"] > 1e-9))
    assert not both.any()                                               # one risk position at any open/close
    # the entry that was blocked is taken at the first close with no shares left
    first_free_close = [d for d in SESSIONS[K + 2:] if res.ledger["DIA_shares"].loc[d] == 0][0]
    assert w["state"].loc[first_free_close] == "entry_signal"


def test_6_changing_future_prices_cannot_change_earlier_signals_or_fills(plugin):
    """Truncating the history, or rewriting every price after row T, leaves every decision up to T
    and every engine fill up to T+1 untouched (the fill-aware query included)."""
    base = _scenario()
    T = K + 4

    def rewrite(data):
        out = {}
        for s, df in data.items():
            df = df.copy()
            rng = np.random.default_rng(99)
            noise = 1 + rng.normal(0, 0.05, N - T - 1)
            df.iloc[T + 1:, df.columns.get_loc("Close")] *= noise
            df.iloc[T + 1:, df.columns.get_loc("Open")] *= noise[::-1]
            out[s] = df
        return out

    w1, r1, _ = _run(plugin, base)
    w2, r2, _ = _run(plugin, rewrite(base))
    cols = RISK + ["state", "selected", "hold_day"]
    pd.testing.assert_frame_equal(w1[cols].iloc[:T + 1], w2[cols].iloc[:T + 1])
    f1 = r1.fills[r1.fills["Date"] <= SESSIONS[T]].reset_index(drop=True)
    f2 = r2.fills[r2.fills["Date"] <= SESSIONS[T]].reset_index(drop=True)
    pd.testing.assert_frame_equal(f1, f2)
    pd.testing.assert_frame_equal(r1.ledger.iloc[:T + 1], r2.ledger.iloc[:T + 1])


def test_holding_age_counts_from_the_entry_not_from_the_delayed_sale(plugin):
    """A time exit is signalled at the fifth close from the entry; a delayed sale never restarts it."""
    def slow_drift(data):
        d = data["DIA"].copy()
        base = d["Close"].iat[K - 3]
        c = d["Close"].to_numpy().copy()
        c[K + 1:] = base * 0.97 * (1 - 0.0005 * np.arange(N - K - 1))   # stays under its SMA
        d["Close"] = c
        d["Open"] = c * (1 + 0.0015 * ((np.arange(N) % 5) - 2))
        data["DIA"] = d
        return data
    w, res, _ = _run(plugin, _scenario(slow_drift))
    exit_row = np.flatnonzero(w["state"].to_numpy() == "exit_signal")[0]
    assert exit_row == K + 5                                             # entry K+1 = day 1 ... day 5 = K+5
    assert w["hold_day"].iat[exit_row] == 5
    assert w["DIA"].iloc[exit_row:exit_row + 4].eq(0.0).all()
