"""H7 / -3% / 3-session revision: registration, signal rules (threshold, lookback, 7-session time exit), saved selection record."""
import importlib
import importlib.util
import json
import os

import numpy as np
import pandas as pd
import pytest

from custom_strategies import etf_dip_mean_reversion as base

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture()
def reg():
    from helpers import registry
    registry._REGISTRY.clear()
    import custom_strategies.etf_dip_longwindow as lw
    import custom_strategies.etf_dip_revision as rev
    importlib.reload(lw)
    importlib.reload(rev)
    return rev, registry.get_target_weight_strategies()


def test_selected_strategy_registered_like_the_baseline(reg):
    rev, strategies = reg
    assert (rev.SELECTED_HOLD, rev.SELECTED_THRESHOLD, rev.SELECTED_LOOKBACK) == (7, -0.03, 3)
    e = strategies[rev.SELECTED_NAME]
    b = strategies["ETF Dip long-window hold5 (SHY/BIL funded)"]          # the unchanged fixed five-session baseline
    for key in ("symbols", "cash_symbol", "cost_bps", "band", "cash_transition", "exposure"):
        assert e[key] == b[key], key
    assert e["cash_symbol"] == "SHY" and e["cash_transition"] == ("BIL", "2007-06-27")
    assert e["cost_bps"] == {"DIA": 5.0, "IWM": 5.0, "QQQ": 5.0, "SHY": 2.0, "BIL": 2.0} and e["band"] == 1.0


def _closes(n=80, drop=0.04, at=40):
    i = np.arange(n)
    wiggle = 100 + 0.2 * np.sin(i)                                       # small noise so 20-session vol is > 0
    out = pd.DataFrame({s: wiggle for s in base.RISK_ETFS}, index=pd.bdate_range("2020-01-01", periods=n))
    path = np.ones(n)
    path[at - 2:at + 1] = np.linspace(1 - drop / 3, 1 - drop, 3)           # three-session slide
    path[at + 1:] = 1 - drop
    out["QQQ"] = wiggle * path
    return out


def _run(closes, **kw):
    return base.dip_signals(closes, start=None, sma_window=len(closes) + 1, lookback=3, drop_threshold=-0.03, max_hold=7, **kw)


def test_threshold_is_three_percent_over_three_sessions():
    quiet = _run(_closes(drop=0.025))                                      # a 2.5% slide never qualifies at -3%
    assert (quiet.state == "entry_signal").sum() == 0
    out = _run(_closes(drop=0.045))
    sig = out.index[out.state == "entry_signal"]
    assert len(sig) >= 1
    r3 = _closes(drop=0.045)["QQQ"].pct_change(3)
    assert sig[0] == r3.index[(r3 <= -0.03).to_numpy().argmax()]            # first close at or below -3% (information up to that close only)
    assert out.loc[sig[0], "selected"] == "QQQ"


def test_entry_session_is_holding_day_one_and_exit_signal_is_the_seventh_close():
    out = _run(_closes(drop=0.045))
    pos = {d: i for i, d in enumerate(out.index)}
    s = out.index[out.state == "entry_signal"][0]
    i0 = pos[s]
    assert out.hold_day.iloc[i0 + 1] == 1 and out.state.iloc[i0 + 1] == "holding"      # fill session = day one
    assert out.QQQ.iloc[i0 + 1] == 0.5 and out.QQQ.iloc[i0] == 0.5                      # 50% target from the signal close until the exit signal
    for k in range(1, 7):
        assert out.hold_day.iloc[i0 + k] == k and out.state.iloc[i0 + k] == "holding"
    assert out.state.iloc[i0 + 7] == "exit_signal" and out.hold_day.iloc[i0 + 7] == 7   # the seventh holding close generates the exit
    assert out.QQQ.iloc[i0 + 7] == 0.0                                                  # target 0 from that close: sold at the next open
    assert out.state.iloc[i0 + 7] != "entry_signal"                                     # the exit-signal close cannot start an entry


def test_ranking_uses_lookback_scaled_volatility_adjusted_dip():
    c = _closes(drop=0.045)
    c["IWM"] = c["IWM"] * np.where(np.arange(len(c)) >= 39, 0.93, 1.0) ** 1     # IWM also qualifies, with a deeper, sharper slide
    out = _run(c)
    first = out.index[out.state == "entry_signal"][0]
    r = c.pct_change(3); vol = c.pct_change().rolling(20).std(ddof=1)
    score = (r / (vol * np.sqrt(3))).loc[first]
    qualifying = score[r.loc[first] <= -0.03]
    assert out.loc[first, "selected"] == qualifying.idxmin()


def test_saved_selection_record_is_the_2005_2014_choice():
    meta = json.load(open(os.path.join(ROOT, "docs/submission_h7/selection_2005_2014.json")))
    assert meta["selected"]["hold_sessions"] == 7 and meta["selected"]["threshold"] == -0.03 and meta["selected"]["lookback_sessions"] == 3
    assert meta["window"] == ["2005-01-01", "2014-12-31"] and meta["last_session_read"] <= "2014-12-31"
    table = pd.read_csv(os.path.join(ROOT, "docs/submission_h7/selection_table_2005_2014.csv"))
    assert len(table) == 60
    best = table.sort_values("rank").iloc[0]
    assert (best.hold_sessions, best.threshold, best.lookback_sessions) == (7, -0.03, 3)
    assert (table["rank"].dropna() >= 1).all()


def test_audit_script_takes_threshold_and_lookback():
    spec = importlib.util.spec_from_file_location("dip_longwindow_audit", os.path.join(ROOT, "scripts/dip_longwindow_audit.py"))
    src = open(spec.origin).read()
    assert '"--threshold"' in src and '"--lookback"' in src and "math.sqrt(LOOK)" in src and "math.sqrt(3)" not in src
