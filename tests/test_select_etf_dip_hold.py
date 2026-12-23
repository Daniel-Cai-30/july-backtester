import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import select_etf_dip_hold as sel  # noqa: E402


def test_sharpe_matches_definition():
    idx = pd.bdate_range("2010-01-01", periods=300)
    rng = np.random.default_rng(0)
    cash = pd.Series(0.0002, index=idx)
    strat = pd.Series(rng.normal(0.0004, 0.01, 300), index=idx)
    ex = strat - cash
    assert sel.excess_sharpe(strat, cash) == pytest.approx(np.sqrt(252) * ex.mean() / ex.std(ddof=1))


@pytest.mark.parametrize("bad", [pd.Series([0.001], index=pd.bdate_range("2010-01-01", periods=1)),
                                 pd.Series(0.0002, index=pd.bdate_range("2010-01-01", periods=50))])
def test_undefined_sharpe_is_none(bad):
    cash = pd.Series(0.0002, index=bad.index)
    assert sel.excess_sharpe(bad, cash) is None            # <2 observations, and zero excess volatility


def test_choose_highest_exact_tie_shorter_undefined_excluded_and_fallback():
    assert sel.choose({2: 0.1, 3: 0.4, 5: 0.2, 10: 0.3, 20: 0.35}) == (3, False, "highest net Sharpe vs cash benchmark")
    assert sel.choose({2: 0.1, 3: 0.4, 5: 0.2, 10: 0.4, 20: 0.0})[0] == 3                     # exact tie -> shorter
    assert sel.choose({2: None, 3: None, 5: None, 10: 0.2, 20: None})[0] == 10                 # undefined excluded
    assert sel.choose({2: None, 3: float("nan"), 5: None, 10: None, 20: None}) == (5, True, "all scores undefined: five sessions retained (fallback)")
    assert sel.choose({2: -0.3, 3: -0.2, 5: -0.5, 10: -0.9, 20: -0.2})[0] == 3                 # negatives are still ranked
