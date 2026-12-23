"""Long-window ETF dip (SHY -> BIL): registration, cash policy resolution, late-product session building."""
import importlib

import numpy as np
import pandas as pd
import pytest

from helpers import target_weight_runner as twr
from helpers import target_weight_portfolio as twp


@pytest.fixture()
def plugin():
    from helpers import registry
    registry._REGISTRY.clear()
    import custom_strategies.etf_dip_longwindow as lw
    importlib.reload(lw)
    return lw, registry.get_target_weight_strategies()


def test_registered_for_every_candidate_with_the_transition(plugin):
    lw, reg = plugin
    assert lw.HOLDS == [2, 3, 5, 10, 20]                       # the pre-declared candidate grid, never expanded
    for n in lw.HOLDS:
        e = reg[lw.long_name(n)]
        assert e["cash_symbol"] == "SHY" and e["cash_transition"] == ("BIL", "2007-06-27")
        assert e["band"] == 1.0 and e["symbols"] == ["DIA", "IWM", "QQQ"]
        assert e["cost_bps"] == {"DIA": 5.0, "IWM": 5.0, "QQQ": 5.0, "SHY": 2.0, "BIL": 2.0}


def test_cash_policy_three_cases(plugin):
    lw, reg = plugin
    e = reg[lw.long_name(5)]
    costs = dict(e["cost_bps"])
    span = twp.xnys_sessions("2005-01-03", "2008-12-31")
    p = twr.resolve_cash_policy(e, span, costs)
    assert p["cash_symbol"] == "SHY" and p["cash_transition"] == ("BIL", "2007-06-27") and p["label"] == "SHY/BIL"
    assert set(p["products"]) == {"DIA", "IWM", "QQQ", "SHY", "BIL"}
    after = twr.resolve_cash_policy(e, twp.xnys_sessions("2015-01-02", "2015-03-31"), costs)
    assert after["cash_symbol"] == "BIL" and after["cash_transition"] is None and "SHY" not in after["cost_bps"]
    before = twr.resolve_cash_policy(e, twp.xnys_sessions("2005-01-03", "2006-12-29"), costs)
    assert before["cash_symbol"] == "SHY" and before["cash_transition"] is None and "BIL" not in before["cost_bps"]


def _frame(idx, price):
    return pd.DataFrame({"Open": price, "Close": price}, index=idx)


def test_build_sessions_late_product_needs_data_only_from_its_transition():
    sess = twp.xnys_sessions("2007-05-01", "2007-08-31")
    eff = pd.Timestamp("2007-06-27")
    data = {"QQQ": _frame(sess, 50.0), "SHY": _frame(sess, 80.0), "BIL": _frame(sess[sess >= "2007-05-30"], 90.0)}
    out = twr.build_sessions(data, ["QQQ", "SHY", "BIL"], "SHY", None, "2007-05-01", "2007-08-31",
                             late_products={"BIL": eff})
    assert out[0] == sess[0] and out[-1] == sess[-1]
    # a gap after the transition is refused; a gap before it is irrelevant
    gap = data["BIL"].drop(sess[40])
    assert sess[40] >= eff
    with pytest.raises(twr.PortfolioDataError, match="BIL is missing"):
        twr.build_sessions({**data, "BIL": gap}, ["QQQ", "SHY", "BIL"], "SHY", None, "2007-05-01", "2007-08-31",
                           late_products={"BIL": eff})
    # without late_products the same data is (correctly) refused: BIL starts after the first session
    with pytest.raises(twr.PortfolioDataError, match="BIL starts"):
        twr.build_sessions(data, ["QQQ", "SHY", "BIL"], "SHY", None, "2007-05-01", "2007-08-31")


def test_probe_matches_the_full_run_prefix_across_the_switch(plugin):
    """The fill-aware probe is the engine itself with the same cash policy: a prefix run equals the full ledger prefix."""
    lw, reg = plugin
    sess = twp.xnys_sessions("2007-04-02", "2007-09-28")
    rng = np.random.default_rng(3)
    px = lambda p0, v: p0 * np.cumprod(1 + rng.normal(0, v, len(sess)))
    o = pd.DataFrame({"DIA": px(90, .01), "IWM": px(60, .015), "QQQ": px(40, .02), "SHY": px(80, .0005), "BIL": px(90, .0002)}, index=sess)
    o.loc[o.index < "2007-05-30", "BIL"] = np.nan
    t = pd.DataFrame(0.0, index=sess, columns=["DIA", "IWM", "QQQ"]); t.iloc[20:25, 2] = 0.5; t.iloc[60:63, 0] = 0.5
    args = dict(risk_symbols=["DIA", "IWM", "QQQ"], exposure=None, band=1.0, cost_bps=reg[lw.long_name(5)]["cost_bps"],
                settlement="gfv_aware", initial_capital=1e5, cash_transition=("BIL", "2007-06-27"))
    full = twp.simulate_target_weights(o, o, t, cash_symbol="SHY", **args)
    for k in (30, 55, 70, 100):
        pre = twp.simulate_target_weights(o.iloc[:k], o.iloc[:k], t.iloc[:k], cash_symbol="SHY", **args)
        cols = ["nav", "cash", "unsettled", "QQQ_shares", "SHY_shares", "BIL_shares"]
        assert pre.ledger[cols].to_numpy() == pytest.approx(full.ledger[cols].iloc[:k].to_numpy(), abs=1e-9)
