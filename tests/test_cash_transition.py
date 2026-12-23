"""Cash-sleeve transition (SHY -> BIL) in the target-weight engine: actual prices, costs, settlement, risk untouched."""
import numpy as np
import pandas as pd
import pytest

from helpers import target_weight_portfolio as twp

SESS = twp.xnys_sessions("2010-03-01", "2010-04-30")
COSTS = {"QQQ": 5.0, "SHY": 2.0, "BIL": 2.0}
NOBIL = {"QQQ": 5.0, "SHY": 2.0}
EFF = SESS[10]          # transition session


def frames(shy=80.0, bil=90.0, qqq=50.0, bil_nan_before=True, qqq_path=None):
    n = len(SESS)
    o = pd.DataFrame({"QQQ": np.full(n, qqq), "SHY": np.full(n, shy), "BIL": np.full(n, bil)}, index=SESS)
    if qqq_path is not None:
        o["QQQ"] = qqq_path
    c = o.copy()
    if bil_nan_before:
        o.loc[o.index < EFF, "BIL"] = np.nan
        c.loc[c.index < EFF, "BIL"] = np.nan
    return o, c


def run(targets=None, o=None, c=None, mode="gfv_aware", transition=True, capital=100000.0, **kw):
    if o is None:
        o, c = frames()
    t = pd.DataFrame(0.0, index=SESS, columns=["QQQ"]) if targets is None else targets
    return twp.simulate_target_weights(o, c, t, ["QQQ"], "SHY", band=1.0, cost_bps=COSTS, settlement=mode,
                                       initial_capital=capital,
                                       cash_transition=("BIL", EFF) if transition else None, **kw)


def test_switch_sells_at_actual_open_buys_at_actual_open_after_settlement():
    r = run()
    f = r.fills
    sale = f[(f.Symbol == "SHY") & (f.Side == "SELL")]
    assert len(sale) == 1 and sale.Date.iloc[0] == EFF and sale.Reason.iloc[0] == "cash_switch"
    shy_sh = f[(f.Symbol == "SHY") & (f.Side == "BUY")].Shares.iloc[0]
    assert sale.Price.iloc[0] == 80.0 and sale.Shares.iloc[0] == pytest.approx(shy_sh)
    assert sale.Cost.iloc[0] == pytest.approx(shy_sh * 80.0 * 0.0002)
    settle = sale.SettlementDate.iloc[0]
    assert settle > EFF                                  # settlement lag is real, not same-open
    buy = f[(f.Symbol == "BIL") & (f.Side == "BUY")]
    assert len(buy) == 1 and buy.Date.iloc[0] == settle and buy.Price.iloc[0] == 90.0
    assert buy.Notional.iloc[0] == pytest.approx(sale.NetCash.iloc[0] / 1.0002)
    # between sale and settlement the proceeds are a receivable, not a holding
    mid = r.ledger.loc[EFF]
    assert mid["SHY_shares"] == 0 and mid["BIL_shares"] == 0 and mid["unsettled"] > 0
    assert (r.ledger.loc[EFF:settle - pd.Timedelta(days=1), "unsettled"] > 0).all()


def test_no_artificial_return_from_price_level_difference():
    """SHY at 80, BIL at 90, both flat: NAV may only fall by the two 2 bp costs and the entry cost."""
    r = run()
    nav = r.nav
    entry = 100000.0 / 1.0002
    sale_net = entry * (1 - 0.0002)
    final = sale_net / 1.0002
    assert nav.iloc[-1] == pytest.approx(final, rel=1e-12)
    assert nav.max() <= 100000.0 and nav.min() >= final - 1e-9
    # no jump anywhere other than the cost sessions
    ret = nav.pct_change().dropna()
    assert (ret.abs() > 1e-3).sum() == 0


def test_cost_not_double_counted():
    r = run()
    assert r.ledger["cost"].sum() == pytest.approx(r.fills["Cost"].sum())
    by = r.fills.groupby("Symbol").Cost.sum()
    shy_notional = r.fills[(r.fills.Symbol == "SHY") & (r.fills.Side == "BUY")].Notional.iloc[0]
    assert by["SHY"] == pytest.approx(shy_notional * 0.0002 + shy_notional * 0.0002)  # one buy + one sell
    assert by["BIL"] == pytest.approx(r.fills[(r.fills.Symbol == "BIL")].Notional.iloc[0] * 0.0002)


def test_pre_inception_bil_prices_are_not_used_or_invented():
    o, c = frames()
    assert o["BIL"].iloc[:10].isna().all()
    r = run(o=o, c=c)
    assert (r.ledger.loc[r.ledger.index < EFF, "BIL_shares"] == 0).all()
    assert (r.ledger.loc[r.ledger.index < EFF, "BIL_value"] == 0).all()
    assert r.ledger["nav"].notna().all()


def test_nan_bil_after_transition_is_refused():
    o, c = frames()
    o.loc[SESS[15], "BIL"] = np.nan
    with pytest.raises(ValueError, match="finite and positive"):
        run(o=o, c=c)


def test_bad_transition_arguments():
    o, c = frames()
    t = pd.DataFrame(0.0, index=SESS, columns=["QQQ"])
    kw = dict(band=1.0, cost_bps=COSTS)
    with pytest.raises(ValueError):
        twp.simulate_target_weights(o, c, t, ["QQQ"], "SHY", cash_transition=("SHY", EFF), **kw)
    with pytest.raises(ValueError):
        twp.simulate_target_weights(o, c, t, ["QQQ"], "SHY", cash_transition=("BIL", SESS[0]), **kw)
    # a date beyond the horizon means "not switched yet": identical to the SHY-only run, BIL prices unused
    late = twp.simulate_target_weights(o.assign(BIL=np.nan), c.assign(BIL=np.nan), t, ["QQQ"], "SHY",
                                       cash_transition=("BIL", SESS[-1] + pd.Timedelta(days=9)), **kw)
    plain = twp.simulate_target_weights(o[["QQQ", "SHY"]], c[["QQQ", "SHY"]], t, ["QQQ"], "SHY", band=1.0, cost_bps=NOBIL)
    assert late.nav.to_numpy() == pytest.approx(plain.nav.to_numpy())
    assert (late.ledger["cash_sleeve"] == "SHY").all()


def _held_targets(buy_i, sell_i):
    t = pd.DataFrame(0.0, index=SESS, columns=["QQQ"])
    t.iloc[buy_i:sell_i, 0] = 0.5          # decided at close of rows buy_i..sell_i-1
    return t


def test_existing_risk_position_untouched_by_switch_even_when_drifted():
    """Position bought before the switch and held through it, with the price drifting down so the
    weight is below the 50% target at the switch: no top-up, no trim, share count constant."""
    path = np.full(len(SESS), 50.0)
    path[7:] = 40.0                                         # drifted well below target weight
    o, c = frames(qqq_path=path)
    t = _held_targets(5, 20)                                # buy at open of row 6, sell at open of row 20
    r = run(targets=t, o=o, c=c)
    sh = r.ledger["QQQ_shares"]
    held = sh[(sh.index >= SESS[6]) & (sh.index < SESS[20])]
    assert held.nunique() == 1 and held.iloc[0] > 0
    qqq_fills = r.fills[r.fills.Symbol == "QQQ"]
    assert list(qqq_fills.Side) == ["BUY", "SELL"]
    assert qqq_fills.Date.iloc[0] == SESS[6]


def test_risk_position_across_switch_matches_no_switch_run_for_risk_leg():
    path = np.full(len(SESS), 50.0)
    path[8:] = np.linspace(50, 44, len(SESS) - 8)
    o, c = frames(qqq_path=path)
    t = _held_targets(5, 20)
    a = run(targets=t, o=o, c=c)
    o2, c2 = o.copy(), c.copy()
    b = twp.simulate_target_weights(o2.drop(columns=["BIL"]), c2.drop(columns=["BIL"]), t, ["QQQ"], "SHY", band=1.0,
                                    cost_bps=NOBIL, settlement="gfv_aware", initial_capital=100000.0)
    assert a.ledger["QQQ_shares"].to_numpy() == pytest.approx(b.ledger["QQQ_shares"].to_numpy())


def test_entry_on_the_switch_session_and_during_settlement_gap():
    t = _held_targets(9, 14)                                # buy at open of SESS[10] == EFF
    r = run(targets=t)
    assert r.ledger.loc[EFF, "QQQ_shares"] > 0
    assert (r.ledger[["cash"]] >= -1e-9).all().all() and (r.ledger[[c for c in r.ledger if c.endswith("_shares")]] >= -1e-12).all().all()
    t2 = _held_targets(10, 14)                              # entry inside the settlement gap, funded by the receivable (gfv_aware)
    r2 = run(targets=t2)
    lots = r2.restrictions
    assert len(lots) >= 1                                   # bought with unsettled SHY proceeds -> locked until they settle
    assert (lots.FreeDate > lots.Date).all()


def test_settled_only_cannot_buy_risk_with_the_receivable():
    t2 = _held_targets(10, 14)
    r = run(targets=t2, mode="settled_only")
    buy = r.fills[(r.fills.Symbol == "QQQ") & (r.fills.Side == "BUY")]
    assert len(buy) == 1
    # SHY sleeve sale proceeds not yet settled -> no QQQ purchase until settled
    settle = r.fills[(r.fills.Reason == "cash_switch")].SettlementDate.iloc[0]
    assert buy.Date.iloc[0] >= settle


def test_ledger_labels_active_sleeve_and_nav_identity():
    r = run()
    led = r.ledger
    assert (led.loc[led.index < EFF, "cash_sleeve"] == "SHY").all()
    assert (led.loc[led.index >= EFF, "cash_sleeve"] == "BIL").all()
    total = sum(led[f"{s}_value"] for s in r.symbols) + led["cash"] + led["unsettled"]
    assert total.to_numpy() == pytest.approx(led["nav"].to_numpy())


def test_no_transition_is_unchanged():
    o, c = frames(bil_nan_before=False)
    t = _held_targets(5, 20)
    a = twp.simulate_target_weights(o[["QQQ", "SHY"]], c[["QQQ", "SHY"]], t, ["QQQ"], "SHY", band=1.0, cost_bps=NOBIL,
                                    settlement="gfv_aware", initial_capital=1e5)
    b = twp.simulate_target_weights(o[["QQQ", "SHY"]], c[["QQQ", "SHY"]], t, ["QQQ"], "SHY", band=1.0, cost_bps=NOBIL,
                                    settlement="gfv_aware", initial_capital=1e5, cash_transition=None)
    pd.testing.assert_frame_equal(a.ledger, b.ledger)
    assert "cash_sleeve" not in a.ledger.columns
