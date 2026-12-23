"""Holding-period sensitivity variants of the time-only ETF dip strategy (research experiment; 2008-2015 only).

Every variant is the time-only control in ``etf_dip_sma_variants.py`` (same entry, volatility-adjusted ranking and tie-breaker, 50% size, costs, band,
settlement, fill-aware entry gate, no SMA exit, no stop, no profit target) with ONE change: the number of holding-session closes after which the exit
signal is generated. The entry session is holding day one; the exit executes at the next permitted open and stays pending until all shares are sold.
Hold 5 is the frozen baseline and must reproduce it exactly. The existing plugins are not modified.
"""

import pandas as pd

from helpers.registry import register_target_weight
from custom_strategies import etf_dip_mean_reversion as base
from custom_strategies.etf_dip_sma_variants import _probe

HOLDS = [2, 3, 5, 10, 20]


def hold_name(n):
    return f"ETF Dip time-only hold{n} (BIL funded)"


def _make(n):
    name = hold_name(n)

    @register_target_weight(
        name=name, symbols=base.RISK_ETFS, cash_symbol=base.CASH_ETF, exposure=None,
        cost_bps={"DIA": 5.0, "IWM": 5.0, "QQQ": 5.0, "BIL": 2.0}, band=1.0, params={},
        portfolio_name="QQQ-IWM-DIA-BIL",
        description=f"ETF dip, time-only exit: signal at the {n}th holding close (entry session = day one), sell at the next open.")
    def variant(data, **kwargs):
        from config import CONFIG
        start = CONFIG.get("start_date")
        closes = pd.concat({s: data[s]["Close"] for s in base.RISK_ETFS}, axis=1)
        first = 0 if start is None else int(closes.index.searchsorted(pd.Timestamp(start)))
        # A window longer than the whole history is all-NaN, so "close > SMA" is never true: time exit only (same trick as the frozen time-only control).
        out = base.dip_signals(closes, start=start, sma_window=len(closes) + 1, max_hold=n,
                               holds_shares=_probe(data, closes.index, first, name))
        return out[base.RISK_ETFS + ["state", "selected", "dip_score", "hold_day"]]

    return variant


for _n in HOLDS:
    _make(_n)
