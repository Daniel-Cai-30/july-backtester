"""Exit-average sensitivity variants of the ETF dip baseline (development-period comparison only).

Every variant is the baseline strategy in ``etf_dip_mean_reversion.py`` (same entry, ranking, 50% size,
costs, band, settlement, fill-aware entry gate) with ONE change: the length of the trailing simple
moving average used by the "close strictly above its SMA" exit signal (that close included).
The five-session time-exit signal is kept in every variant. ``None`` removes the SMA exit entirely.

This file only registers wrappers; the signal logic is ``dip_signals`` from the baseline module.
"""

import pandas as pd

from helpers.registry import register_target_weight
from custom_strategies import etf_dip_mean_reversion as base

SMA_VARIANTS = [3, 5, 10, 20, 50, None]


def variant_name(sma):
    return f"ETF Dip exit SMA{sma} (BIL funded)" if sma else "ETF Dip exit time-only (BIL funded)"


def _probe(data, idx, first, name):
    """Same engine-backed ``holds_shares`` as the baseline, but reading THIS variant's settings."""
    from config import CONFIG
    from helpers import target_weight_portfolio as twp
    from helpers.registry import get_target_weight_strategies
    from helpers.target_weight_runner import resolve_settings

    settings = resolve_settings(get_target_weight_strategies()[name], CONFIG)
    capital = float(CONFIG.get("initial_capital", 100000.0))
    sessions = idx[first:]
    products = base.RISK_ETFS + [base.CASH_ETF]
    opens = pd.DataFrame({s: data[s]["Open"].reindex(sessions) for s in products})
    closes = pd.DataFrame({s: data[s]["Close"].reindex(sessions) for s in products})

    def holds_shares(i, weights):
        k = i + 1 - first
        result = twp.simulate_target_weights(
            opens.iloc[:k], closes.iloc[:k], weights.iloc[first:i + 1][base.RISK_ETFS], base.RISK_ETFS,
            base.CASH_ETF, exposure=None, band=settings["band"], cost_bps=settings["cost_bps"],
            settlement=settings["settlement"], settlement_rules=settings["rules"], initial_capital=capital)
        last = result.ledger.iloc[-1]
        return any(last[f"{s}_shares"] > 1e-9 for s in base.RISK_ETFS)

    return holds_shares


def _make(sma):
    name = variant_name(sma)
    label = f"{sma}-session SMA" if sma else "no SMA (time exit only)"

    @register_target_weight(
        name=name, symbols=base.RISK_ETFS, cash_symbol=base.CASH_ETF, exposure=None,
        cost_bps={"DIA": 5.0, "IWM": 5.0, "QQQ": 5.0, "BIL": 2.0}, band=1.0, params={},
        portfolio_name="QQQ-IWM-DIA-BIL",
        description=f"ETF dip baseline; exit signal = close above its {label}, or the 5th holding close.")
    def variant(data, **kwargs):
        from config import CONFIG
        start = CONFIG.get("start_date")
        closes = pd.concat({s: data[s]["Close"] for s in base.RISK_ETFS}, axis=1)
        first = 0 if start is None else int(closes.index.searchsorted(pd.Timestamp(start)))
        # A window longer than the whole history is all-NaN, so "close > SMA" is never true: time exit only.
        window = sma if sma else len(closes) + 1
        out = base.dip_signals(closes, start=start, sma_window=window,
                               holds_shares=_probe(data, closes.index, first, name))
        return out[base.RISK_ETFS + ["state", "selected", "dip_score", "hold_day"]]

    return variant


for _s in SMA_VARIANTS:
    _make(_s)
