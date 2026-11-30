import numpy as np
import pandas as pd

from crackspread import forecast


def test_recursive_forecasts_use_only_realized_targets():
    idx = pd.date_range("1990-01-31", periods=300, freq="ME")
    rng = np.random.default_rng(0)
    p = pd.DataFrame({"x": rng.standard_normal(300)}, index=idx)
    y = pd.Series(rng.standard_normal(300), index=idx)
    a = forecast.recursive(p, y, ("x",), 6, "1995-01-31")
    z = y.copy()
    z.iloc[200:] += 100.0
    b = forecast.recursive(p, z, ("x",), 6, "1995-01-31")
    cut = idx[205]
    pd.testing.assert_series_equal(a.forecast.loc[:cut], b.forecast.loc[:cut])
    assert a.forecast.loc[idx[207]] != b.forecast.loc[idx[207]]


def test_pesaran_timmermann():
    rng = np.random.default_rng(1)
    a = rng.standard_normal(500)
    sr, p = forecast.pesaran_timmermann(a, a + 0.3 * rng.standard_normal(500))
    assert sr > 0.8 and p < 0.001
    sr, p = forecast.pesaran_timmermann(a, rng.standard_normal(500))
    assert p > 0.01
