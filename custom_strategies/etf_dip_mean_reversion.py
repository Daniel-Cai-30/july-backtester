"""Baseline fixed-size ETF dip mean reversion, fully funded with BIL.

A deterministic baseline (no machine learning, no confidence sizing, no tuning).
It runs on the target-weight portfolio engine so QQQ, IWM, DIA and BIL share ONE
account (``docs/TARGET_WEIGHT_PORTFOLIOS.md``).

Entry (decided at the close of session ``t``, executed at the open of ``t+1``)
-----------------------------------------------------------------------------
* ``three_day_return = close[t] / close[t-3] - 1`` for each risk ETF.
* An ETF qualifies when ``three_day_return <= -0.02``.
* Only when NO risk position is active. If several qualify, rank by
  ``dip_score = three_day_return / (daily_vol * sqrt(3))`` where ``daily_vol`` is
  the sample (ddof=1) standard deviation of the last 20 daily returns ending at
  ``t``. The most negative score wins; an exact tie goes to the alphabetically
  first ticker. Missing history or zero volatility is skipped.
* Target weight 50% of account equity in the chosen ETF, remainder in BIL.

Hold
----
The engine only trades a product when it is first targeted, when its target
returns to zero, or when its weight drifts more than ``band`` from target. The
band is registered at 100% (a drift can never exceed it), so the shares bought
at the entry open are held untouched until the exit: no top-ups, no trims, no
averaging down.

Exit
----
The entry session is holding day one. At each close from the entry session's
close on, exit when the ETF closes strictly above its 5-session simple moving
average (that close included), or when the position has been held through five
session closes. The exit executes at the next open. The close on which an exit
is generated cannot also start a new entry; fresh entries are considered at the
close of the session in which the exit executes.

One active position, including a delayed exit
----------------------------------------------
In a cash account, shares bought with the proceeds of a BIL sale that has not yet
settled cannot be sold until it does (good-faith rule, ``portfolio_settlement:
gfv_aware``). A one-day trade can therefore leave the ETF unsold at the next open
(it exits a session later, or in two pieces). "No active risk position" means the
account really holds no shares, so while an exit is still pending the plugin does
NOT take a new entry (``state == "entry_blocked"``). It learns this by running the
engine's own ``simulate_target_weights`` over the history so far (same prices,
costs and settlement as the real run, causal) and asking whether any risk shares
are still held at the signal close. No other simulator is involved; the reported
results come from the one real engine run.

Costs (assumed all-in, not broker fees): 5 bps per side on QQQ/IWM/DIA, 2 bps
per side on BIL, charged once per fill by the engine. BIL distributions reach
NAV only through Yahoo total-return prices; no interest is added a second time.

This module only DECIDES targets from completed closes. Fills, funding,
settlement and costs are the engine's.
"""

import numpy as np
import pandas as pd

from helpers.registry import register_target_weight

RISK_ETFS = ["DIA", "IWM", "QQQ"]          # alphabetical = purchase priority and tie order
CASH_ETF = "BIL"
STRATEGY_NAME = "ETF Dip Mean Reversion (BIL funded)"

DROP_THRESHOLD = -0.02    # three-day return at or below this qualifies
RETURN_LOOKBACK = 3
VOL_WINDOW = 20
SMA_WINDOW = 5
MAX_HOLD_SESSIONS = 5
POSITION_FRACTION = 0.5
PENDING_EXIT_LOOKBACK = 10   # sessions after an exit signal in which a delayed sale is possible


def dip_signals(closes: pd.DataFrame, start=None, drop_threshold: float = DROP_THRESHOLD,
                lookback: int = RETURN_LOOKBACK, vol_window: int = VOL_WINDOW,
                sma_window: int = SMA_WINDOW, max_hold: int = MAX_HOLD_SESSIONS,
                size: float = POSITION_FRACTION, holds_shares=None) -> pd.DataFrame:
    """Target weights (one column per ETF) decided at each session close, plus diagnostics.

    ``closes`` has one column per risk ETF and one row per session (warm-up
    included). Row ``t`` uses closes up to and including ``t`` only. The state
    machine starts flat at the first session ``>= start`` so a position can never
    be carried in from warm-up history.

    Diagnostics: ``state`` (flat / entry_signal / holding / exit_signal),
    ``selected`` (ticker chosen or held), ``dip_score`` (of the selected ETF at
    entry), ``hold_day`` (holding-day number at this close, 0 before the fill).

    ``holds_shares(i, weights)`` (optional) answers "does the account still hold risk
    shares at the close of session ``i``, given the targets decided before it?". It is
    consulted only for a candidate entry within ``PENDING_EXIT_LOOKBACK`` sessions of
    an exit signal; ``True`` means the exit has not finished, so the entry is blocked.
    """
    closes = closes.sort_index(axis=1)                       # alphabetical tie-break
    ret_n = closes / closes.shift(lookback) - 1
    daily = closes.pct_change(fill_method=None)
    vol = daily.rolling(vol_window).std(ddof=1)
    dip = ret_n / (vol * np.sqrt(lookback))
    sma = closes.rolling(sma_window).mean()

    n = len(closes)
    first = 0 if start is None else int(closes.index.searchsorted(pd.Timestamp(start)))
    weights = pd.DataFrame(0.0, index=closes.index, columns=closes.columns)
    state = np.array(["flat"] * n, dtype=object)
    selected = np.array([""] * n, dtype=object)
    dip_sel = np.full(n, np.nan)
    hold_day = np.zeros(n, dtype=int)

    held, entry_i, last_exit_i = None, None, -10**9
    for i in range(first, n):
        if held is not None:
            # i is always >= entry_i here: the signal row `entry_i - 1` `continue`s below.
            if i >= entry_i:                                 # entry session = holding day one
                day = i - entry_i + 1
                c, m = closes[held].iat[i], sma[held].iat[i]
                trend_exit = bool(np.isfinite(c) and np.isfinite(m) and c > m)
                if trend_exit or day >= max_hold:
                    state[i], selected[i], hold_day[i] = "exit_signal", held, day
                    held, last_exit_i = None, i              # target 0 from this close
                    continue                                 # no new entry on an exit-signal close
                weights.at[weights.index[i], held] = size
                state[i], selected[i], hold_day[i] = "holding", held, day
                continue
        best, best_score = None, np.inf
        for sym in closes.columns:                           # alphabetical
            r, s = ret_n[sym].iat[i], dip[sym].iat[i]
            v = vol[sym].iat[i]
            if not (np.isfinite(r) and np.isfinite(v) and v > 0 and np.isfinite(s)):
                continue
            if r <= drop_threshold and s < best_score:       # strict: exact tie keeps the earlier ticker
                best, best_score = sym, s
        if (best is not None and holds_shares is not None
                and i - last_exit_i <= PENDING_EXIT_LOOKBACK and holds_shares(i, weights)):
            state[i], selected[i], dip_sel[i] = "entry_blocked", best, best_score
            continue                                         # old shares not fully sold yet
        if best is not None:
            weights.at[weights.index[i], best] = size
            state[i], selected[i], dip_sel[i] = "entry_signal", best, best_score
            held, entry_i = best, i + 1                      # next session is holding day one
    out = weights.copy()
    out["state"], out["selected"], out["dip_score"], out["hold_day"] = state, selected, dip_sel, hold_day
    return out


def _engine_probe(data, idx, first):
    """``holds_shares(i, weights)`` backed by the real engine (see the module docstring)."""
    from config import CONFIG
    from helpers import target_weight_portfolio as twp
    from helpers.registry import get_target_weight_strategies
    from helpers.target_weight_runner import resolve_settings

    settings = resolve_settings(get_target_weight_strategies()[STRATEGY_NAME], CONFIG)
    capital = float(CONFIG.get("initial_capital", 100000.0))
    sessions = idx[first:]
    products = RISK_ETFS + [CASH_ETF]
    opens = pd.DataFrame({s: data[s]["Open"].reindex(sessions) for s in products})
    closes = pd.DataFrame({s: data[s]["Close"].reindex(sessions) for s in products})

    def holds_shares(i, weights):
        k = i + 1 - first
        result = twp.simulate_target_weights(
            opens.iloc[:k], closes.iloc[:k], weights.iloc[first:i + 1][RISK_ETFS], RISK_ETFS, CASH_ETF,
            exposure=None, band=settings["band"], cost_bps=settings["cost_bps"],
            settlement=settings["settlement"], settlement_rules=settings["rules"], initial_capital=capital)
        last = result.ledger.iloc[-1]
        return any(last[f"{s}_shares"] > 1e-9 for s in RISK_ETFS)

    return holds_shares


@register_target_weight(
    name=STRATEGY_NAME,
    symbols=RISK_ETFS,
    cash_symbol=CASH_ETF,
    exposure=None,
    cost_bps={"DIA": 5.0, "IWM": 5.0, "QQQ": 5.0, "BIL": 2.0},
    band=1.0,                       # drift can never exceed 100 pp: no rebalancing while holding
    params={},
    portfolio_name="QQQ-IWM-DIA-BIL",
    description=("Buy the most oversold of QQQ/IWM/DIA after a 3-day drop of 2% or more; 50% of equity, "
                 "one position, exit above the 5-day SMA or after 5 sessions; idle cash in BIL."),
)
def etf_dip_mean_reversion(data, **kwargs):
    try:
        from config import CONFIG
        start = CONFIG.get("start_date")
    except Exception:                                        # pragma: no cover - config always importable
        start = None
    closes = pd.concat({s: data[s]["Close"] for s in RISK_ETFS}, axis=1)
    first = 0 if start is None else int(closes.index.searchsorted(pd.Timestamp(start)))
    out = dip_signals(closes, start=start, holds_shares=_engine_probe(data, closes.index, first))
    return out[RISK_ETFS + ["state", "selected", "dip_score", "hold_day"]]
