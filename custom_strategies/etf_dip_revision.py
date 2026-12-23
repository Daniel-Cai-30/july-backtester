"""ETF dip, SELECTED revision: hold 7 sessions, entry at a cumulative decline of >= 3% over 3 sessions (SHY/BIL funded).

Everything except the three settings below is IDENTICAL to ``etf_dip_longwindow`` (the engine, cash policy, costs,
settlement, candidate ranking, 50% single position, next-open execution, time-only exit, pending-exit blocking). The signal
state machine is ``etf_dip_mean_reversion.dip_signals`` imported unchanged; only its documented parameters are passed.

Selection record: docs/submission_h7/SELECTION_RECORD_2026-12-23.md (parameters chosen on 2005-01-01..2014-12-31 only).
Holding sessions: the entry session (the first session the shares are owned, i.e. the fill open) is holding day one; the exit
signal is generated at the close of holding day 7; the sale is instructed for the NEXT permitted open (session 8) and stays
pending until every share is sold.
"""

import pandas as pd

from helpers.registry import register_target_weight
from custom_strategies import etf_dip_mean_reversion as base
from custom_strategies.etf_dip_longwindow import BIL_TRANSITION, COSTS, INITIAL_CASH, NEW_CASH, _probe

SELECTED_HOLD = 7
SELECTED_THRESHOLD = -0.03          # cumulative return over LOOKBACK sessions at or below -3%
SELECTED_LOOKBACK = 3
SELECTED_NAME = "ETF Dip selected H7 thr3 lb3 (SHY/BIL funded)"


@register_target_weight(
    name=SELECTED_NAME, symbols=base.RISK_ETFS, cash_symbol=INITIAL_CASH, exposure=None, cost_bps=COSTS, band=1.0, params={},
    portfolio_name="QQQ-IWM-DIA-SHY-BIL", cash_transition=(NEW_CASH, BIL_TRANSITION),
    description=(f"ETF dip: {SELECTED_LOOKBACK}-session return <= {SELECTED_THRESHOLD:.0%}, time-only exit after {SELECTED_HOLD} holding closes; "
                 f"cash in SHY until {BIL_TRANSITION}, then BIL."))
def etf_dip_selected(data, **kwargs):
    from config import CONFIG
    start = CONFIG.get("start_date")
    closes = pd.concat({s: data[s]["Close"] for s in base.RISK_ETFS}, axis=1)
    first = 0 if start is None else int(closes.index.searchsorted(pd.Timestamp(start)))
    out = base.dip_signals(closes, start=start, drop_threshold=SELECTED_THRESHOLD, lookback=SELECTED_LOOKBACK,
                           sma_window=len(closes) + 1, max_hold=SELECTED_HOLD,
                           holds_shares=_probe(data, closes.index, first, SELECTED_NAME))
    return out[base.RISK_ETFS + ["state", "selected", "dip_score", "hold_day"]]
