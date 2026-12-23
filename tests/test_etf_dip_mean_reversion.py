"""Signal-logic tests for custom_strategies/etf_dip_mean_reversion.py (synthetic prices only)."""

import numpy as np
import pandas as pd
import pytest

from custom_strategies.etf_dip_mean_reversion import dip_signals

IDX = pd.bdate_range("2020-01-01", periods=60)


def _flat(n=60, noise=0.001, seed=0):
    """Three ETFs drifting with tiny noise (so the 20-day vol is positive and similar)."""
    rng = np.random.default_rng(seed)
    cols = {}
    for sym in ["DIA", "IWM", "QQQ"]:
        cols[sym] = 100 * np.cumprod(1 + rng.normal(0, noise, n))
    return pd.DataFrame(cols, index=IDX[:n])


def _set_drop(df, sym, row, total=-0.03):
    """Make close[row] / close[row-3] - 1 == total with the whole drop landing on `row`.

    The two closes before it are held at close[row-3], so no EARLIER row crosses the threshold.
    """
    base = df[sym].iat[row - 3]
    col = df.columns.get_loc(sym)
    df.iloc[row - 2, col] = base
    df.iloc[row - 1, col] = base
    df.iloc[row, col] = base * (1 + total)
    return df


def test_entry_signal_row_and_weight():
    df = _set_drop(_flat(), "QQQ", 30)
    out = dip_signals(df)
    assert out.at[IDX[30], "QQQ"] == 0.5
    assert out.at[IDX[30], "state"] == "entry_signal"
    assert (out.loc[IDX[:30], ["DIA", "IWM", "QQQ"]] == 0).all().all()


def test_threshold_is_inclusive_and_strict_above():
    df = _flat()
    df = _set_drop(df, "QQQ", 30, total=-0.0199)
    assert dip_signals(df).at[IDX[30], "QQQ"] == 0.0
    df = _set_drop(_flat(), "QQQ", 30, total=-0.02)
    r = df["QQQ"].iat[30] / df["QQQ"].iat[27] - 1
    assert (dip_signals(df).at[IDX[30], "QQQ"] == 0.5) == (r <= -0.02)


def test_most_negative_dip_score_wins_not_most_negative_return():
    df = _flat()
    # DIA: smaller raw drop but its vol is tiny -> far more negative dip_score is NOT guaranteed,
    # so compute the scores and assert the winner is the argmin.
    df = _set_drop(df, "DIA", 30, total=-0.025)
    df = _set_drop(df, "IWM", 30, total=-0.06)
    # make IWM much noisier so its 6% drop is a smaller z-score than DIA's 2.5%
    rng = np.random.default_rng(5)
    df.loc[IDX[8:27], "IWM"] = df["IWM"].iat[7] * np.cumprod(1 + rng.normal(0, 0.05, 19))
    df = _set_drop(df, "IWM", 30, total=-0.06)
    out = dip_signals(df)
    ret3 = df / df.shift(3) - 1
    vol = df.pct_change().rolling(20).std(ddof=1)
    score = ret3 / (vol * np.sqrt(3))
    q = [s for s in df.columns if ret3[s].iat[30] <= -0.02]
    assert set(q) >= {"DIA", "IWM"}
    winner = min(q, key=lambda s: score[s].iat[30])
    assert out.at[IDX[30], winner] == 0.5
    assert out.loc[IDX[30], ["DIA", "IWM", "QQQ"]].sum() == 0.5
    assert winner == "DIA", "this fixture is built so the noisier IWM has the weaker z-score"


def test_exact_tie_goes_to_alphabetical_ticker():
    n = 40
    base = 100 * np.cumprod(1 + np.random.default_rng(1).normal(0, 0.002, n))
    df = pd.DataFrame({"DIA": base, "IWM": base, "QQQ": base}, index=IDX[:n])
    for s in df.columns:
        df = _set_drop(df, s, 30, -0.03)
    out = dip_signals(df)
    assert out.at[IDX[30], "DIA"] == 0.5 and out.at[IDX[30], "IWM"] == 0 and out.at[IDX[30], "QQQ"] == 0


def test_missing_history_is_skipped():
    df = _flat()
    df.iloc[:25, df.columns.get_loc("QQQ")] = np.nan          # no history before row 25
    df = _set_drop(df, "QQQ", 30, -0.05)                       # only 5 returns: vol(20) undefined
    out = dip_signals(df)
    assert out.at[IDX[30], "QQQ"] == 0.0


def test_hold_day_counting_and_five_session_exit():
    df = _flat()
    df = _set_drop(df, "QQQ", 30, -0.04)
    # keep falling 0.5%/day so the close never gets above its 5-day SMA
    for k in range(31, 40):
        df.iloc[k, df.columns.get_loc("QQQ")] = df["QQQ"].iat[k - 1] * 0.995
    out = dip_signals(df)
    assert out.at[IDX[30], "state"] == "entry_signal"          # signal close; fill at open of row 31
    days = [(out.at[IDX[k], "hold_day"], out.at[IDX[k], "state"]) for k in range(31, 36)]
    assert days == [(1, "holding"), (2, "holding"), (3, "holding"), (4, "holding"), (5, "exit_signal")]
    assert out.at[IDX[34], "QQQ"] == 0.5 and out.at[IDX[35], "QQQ"] == 0.0


def test_sma_exit_uses_close_strictly_above_sma_including_today():
    df = _flat()
    df = _set_drop(df, "QQQ", 30, -0.04)
    df.iloc[31, df.columns.get_loc("QQQ")] = df["QQQ"].iat[30] * 1.10   # big bounce on the fill session
    out = dip_signals(df)
    sma5 = df["QQQ"].rolling(5).mean()
    assert df["QQQ"].iat[31] > sma5.iat[31]
    assert out.at[IDX[31], "state"] == "exit_signal" and out.at[IDX[31], "hold_day"] == 1
    assert out.at[IDX[31], "QQQ"] == 0.0


def test_no_new_entry_on_exit_signal_close_but_allowed_next_close():
    df = _flat()
    df = _set_drop(df, "QQQ", 30, -0.04)
    df.iloc[31, df.columns.get_loc("QQQ")] = df["QQQ"].iat[30] * 1.10   # exit signal at row 31
    df = _set_drop(df, "IWM", 31, -0.05)                                # IWM also qualifies on that close
    out = dip_signals(df)
    assert out.at[IDX[31], "state"] == "exit_signal"
    assert out.loc[IDX[31], ["DIA", "IWM", "QQQ"]].sum() == 0.0         # IWM signal NOT taken that close
    df2 = _set_drop(df.copy(), "IWM", 32, -0.05)                        # a fresh dip the next close
    out2 = dip_signals(df2)
    assert out2.at[IDX[32], "state"] == "entry_signal"


def test_only_one_position_and_no_replacement():
    df = _flat()
    df = _set_drop(df, "QQQ", 30, -0.04)
    for k in range(31, 36):
        df.iloc[k, df.columns.get_loc("QQQ")] = df["QQQ"].iat[k - 1] * 0.995
    df = _set_drop(df, "IWM", 32, -0.08)                                # bigger dip while QQQ is held
    out = dip_signals(df)
    risk = out[["DIA", "IWM", "QQQ"]]
    assert (risk.sum(axis=1) <= 0.5 + 1e-12).all()
    assert (risk["IWM"].loc[IDX[31]:IDX[35]] == 0).all()
    assert (risk["QQQ"].loc[IDX[30]:IDX[34]] == 0.5).all()


def test_no_lookahead_future_changes_do_not_move_past_targets():
    df = _flat()
    df = _set_drop(df, "QQQ", 30, -0.04)
    base = dip_signals(df)
    for cut in (30, 32, 35):
        mutated = df.copy()
        mutated.iloc[cut + 1:] = mutated.iloc[cut + 1:] * 3.0 + 7.0     # rewrite the future
        got = dip_signals(mutated)
        cols = ["DIA", "IWM", "QQQ", "state", "hold_day"]
        pd.testing.assert_frame_equal(got.loc[IDX[:cut + 1], cols], base.loc[IDX[:cut + 1], cols])


def test_state_machine_starts_flat_at_start_date():
    df = _flat()
    df = _set_drop(df, "QQQ", 30, -0.04)
    out = dip_signals(df, start=IDX[32])
    assert (out.loc[IDX[:32], ["DIA", "IWM", "QQQ"]] == 0).all().all()  # nothing carried from warm-up


def test_entry_blocked_while_a_delayed_exit_still_holds_shares():
    df = _flat()
    df = _set_drop(df, "QQQ", 30, -0.04)
    df.iloc[31, df.columns.get_loc("QQQ")] = df["QQQ"].iat[30] * 1.10   # exit signal at row 31
    df = _set_drop(df, "IWM", 32, -0.05)                                # fresh dip at row 32

    calls = []

    def still_holding(i, weights):
        calls.append(i)
        return i == 32                                                 # the sale has not happened by row 32's close

    out = dip_signals(df, holds_shares=still_holding)
    assert out.at[IDX[32], "state"] == "entry_blocked"
    assert out.loc[IDX[32], ["DIA", "IWM", "QQQ"]].sum() == 0.0        # no replacement entry
    assert calls[0] == 32 and 31 not in calls                         # asked only when a candidate exists

    df2 = _set_drop(df.copy(), "IWM", 33, -0.05)                       # dip persists; shares now gone
    out2 = dip_signals(df2, holds_shares=lambda i, w: i == 32)
    assert out2.at[IDX[33], "state"] == "entry_signal"


def test_probe_not_consulted_far_from_an_exit():
    df = _set_drop(_flat(), "QQQ", 30, -0.04)
    out = dip_signals(df, holds_shares=lambda i, w: pytest.fail("probe should not run: no exit yet"))
    assert out.at[IDX[30], "state"] == "entry_signal"
