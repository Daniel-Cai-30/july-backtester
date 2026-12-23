"""Long-window ETF dip, time-only exit, holding period H (2005-2025 protocol), idle cash in SHY then BIL.

Identical rules to the audited time-only control (``etf_dip_hold_variants.py`` / ``etf_dip_mean_reversion.dip_signals``,
which this module IMPORTS UNCHANGED): entry at close[t]/close[t-3]-1 <= -2%, rank by 3-session return /
(20-session sample vol * sqrt(3)), most negative wins, alphabetical tie-break, 50% of equity, one position, no resizing,
exit signal at the H-th holding close (entry session = day one), sell at the next permitted open, pending until fully
sold, a new entry blocked while old shares remain (engine-backed probe). No SMA exit, stop, target or confidence model.

The only difference from the BIL-funded control is the cash sleeve: SHY until the BIL transition open, BIL afterwards,
switched by the engine with real sales/purchases, costs and settlement (``cash_transition``).

BIL_TRANSITION fixed by instrument availability, never by performance: Yahoo's first BIL bar is 2007-05-30; the
transition is the open of the 21st BIL session (the first session after 20 complete BIL sessions, the same 20-session
convention as the volatility window) = 2007-06-27.
"""

import pandas as pd

from helpers.registry import register_target_weight
from custom_strategies import etf_dip_mean_reversion as base

HOLDS = [2, 3, 5, 10, 20]
INITIAL_CASH = "SHY"
NEW_CASH = "BIL"
BIL_TRANSITION = "2007-06-27"
COSTS = {"DIA": 5.0, "IWM": 5.0, "QQQ": 5.0, "SHY": 2.0, "BIL": 2.0}


def long_name(n):
    return f"ETF Dip long-window hold{n} (SHY/BIL funded)"


def _probe(data, idx, first, name):
    """``holds_shares(i, weights)`` backed by the real engine with THIS strategy's cash policy (SHY -> BIL)."""
    from config import CONFIG
    from helpers import target_weight_portfolio as twp
    from helpers.registry import get_target_weight_strategies
    from helpers.target_weight_runner import resolve_cash_policy, resolve_settings

    entry = get_target_weight_strategies()[name]
    settings = resolve_settings(entry, CONFIG)
    capital = float(CONFIG.get("initial_capital", 100000.0))
    sessions = idx[first:]
    policy = resolve_cash_policy(entry, sessions, settings["cost_bps"])
    cols = policy["products"]
    opens = pd.DataFrame({s: data[s]["Open"].reindex(sessions) for s in set(cols) | {NEW_CASH, INITIAL_CASH}})
    closes = pd.DataFrame({s: data[s]["Close"].reindex(sessions) for s in set(cols) | {NEW_CASH, INITIAL_CASH}})
    settle_map = twp.settlement_dates(sessions, settings["rules"])      # a pure calendar function: valid for every prefix
    kw = {}
    if policy["cash_transition"]:
        kw["cash_transition"] = policy["cash_transition"]

    def holds_shares(i, weights):
        k = i + 1 - first
        result = twp.simulate_target_weights(
            opens.iloc[:k], closes.iloc[:k], weights.iloc[first:i + 1][base.RISK_ETFS], base.RISK_ETFS,
            policy["cash_symbol"], exposure=None, band=settings["band"], cost_bps=policy["cost_bps"],
            settlement=settings["settlement"], settle_map=settle_map, settlement_rules=settings["rules"],
            initial_capital=capital, **kw)
        last = result.ledger.iloc[-1]
        return any(last[f"{s}_shares"] > 1e-9 for s in base.RISK_ETFS)

    return holds_shares


def _make(n):
    name = long_name(n)

    @register_target_weight(
        name=name, symbols=base.RISK_ETFS, cash_symbol=INITIAL_CASH, exposure=None, cost_bps=COSTS, band=1.0, params={},
        portfolio_name="QQQ-IWM-DIA-SHY-BIL", cash_transition=(NEW_CASH, BIL_TRANSITION),
        description=f"ETF dip, time-only exit after {n} holding closes; cash in SHY until {BIL_TRANSITION}, then BIL.")
    def variant(data, **kwargs):
        from config import CONFIG
        start = CONFIG.get("start_date")
        closes = pd.concat({s: data[s]["Close"] for s in base.RISK_ETFS}, axis=1)
        first = 0 if start is None else int(closes.index.searchsorted(pd.Timestamp(start)))
        out = base.dip_signals(closes, start=start, sma_window=len(closes) + 1, max_hold=n,
                               holds_shares=_probe(data, closes.index, first, name))
        return out[base.RISK_ETFS + ["state", "selected", "dip_score", "hold_day"]]

    return variant


for _n in HOLDS:
    _make(_n)
