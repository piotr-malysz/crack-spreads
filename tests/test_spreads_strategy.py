import numpy as np
import pandas as pd
import pytest

from crackspread import spreads
from crackspread import strategy as st


def _levels(n=600, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-04", periods=n)
    cl = 70 + np.cumsum(rng.standard_normal(n))
    rb = cl + 15 + np.cumsum(0.3 * rng.standard_normal(n))
    ho = cl + 20 + np.cumsum(0.3 * rng.standard_normal(n))
    return pd.DataFrame({"cl": cl, "rb": rb, "ho": ho}, index=idx)


def test_321_definition():
    lv = _levels()
    s = spreads.build(lv)
    np.testing.assert_allclose(s["321"], (2 * lv.rb + lv.ho - 3 * lv.cl) / 3)
    np.testing.assert_allclose(s["gasoline"], lv.rb - lv.cl)


def test_half_life_of_ar1():
    rng = np.random.default_rng(1)
    x = np.zeros(20000)
    for t in range(1, len(x)):
        x[t] = 0.9 * x[t - 1] + rng.standard_normal()
    assert spreads.half_life(pd.Series(x)) == pytest.approx(np.log(0.5) / np.log(0.9), rel=0.05)


def test_positions_enter_exit_and_freeze():
    z = pd.Series([0.0, 2.5, 1.0, 0.2, -0.1, -3.0, -1.0, 0.5, 0.5, 2.7])
    frozen = pd.Series(False, index=z.index)
    frozen.iloc[7] = True  # z crosses zero on a frozen day: the exit waits for the next day
    p = st.positions(z, 2.0, frozen).tolist()
    assert p == [0, -1, -1, -1, 0, 1, 1, 1, 0, -1]


def test_seasonal_component_uses_past_years_only():
    lv = _levels(n=2600)
    sp = spreads.build(lv)["gasoline"]
    a = st.seasonal_component(sp)
    moved = sp.copy()
    moved.loc["2017-01-01":] += 50.0
    b = st.seasonal_component(moved)
    pd.testing.assert_series_equal(a.loc[:"2016-12-31"], b.loc[:"2016-12-31"])


def test_pnl_timing_and_sizing():
    idx = pd.bdate_range("2020-01-01", periods=6)
    legs = pd.DataFrame({"ret": [0.0, 0.01, -0.02, 0.03, 0.01, 0.0], "gross": 2.0, "sd": 0.01}, index=idx)
    pos = pd.Series([0, 1, 1, 0, 0, 0], index=idx, dtype=float)
    out = st.pnl(pos, legs, cost_bp=0.0, target_vol=None)
    np.testing.assert_allclose(out.gross.to_numpy(), [0, 0, -0.02, 0.03, 0, 0])
    sized = st.sized(pos, legs, 0.10)
    assert sized.iloc[1] == pytest.approx(0.10 / np.sqrt(252) / 0.01)
    assert sized.iloc[2] == sized.iloc[1]
    costly = st.pnl(pos, legs, cost_bp=10.0, target_vol=None)
    assert costly.net.sum() < out.net.sum()
