import numpy as np
import pandas as pd

from crackspread import orlen


def _synthetic(n=120, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.period_range("2010-01", periods=n, freq="M")
    x = pd.DataFrame(np.cumsum(rng.normal(size=(n, 2)), axis=0), index=idx, columns=["a", "b"])
    y = 0.4 * x["a"] - 0.2 * x["b"] + 5 + np.cumsum(rng.normal(scale=0.05, size=n))
    return y, x


def test_change_betas_recover_known_coefficients():
    y, x = _synthetic()
    beta = orlen.change_betas(y, x)
    assert abs(beta["a"] - 0.4) < 0.03 and abs(beta["b"] + 0.2) < 0.03


def test_nowcast_does_not_use_the_target_period():
    y, x = _synthetic()
    base = orlen.nowcast(y, x, "2015-01")
    shocked = y.copy()
    shocked.loc[pd.Period("2016-06", "M")] += 100.0
    again = orlen.nowcast(shocked, x, "2015-01")
    t = pd.Period("2016-06", "M")
    assert again.loc[t, "nowcast"] == base.loc[t, "nowcast"]
    assert again.loc[t, "actual"] == base.loc[t, "actual"] + 100.0


def test_nowcast_beats_last_value_when_cracks_drive_the_margin():
    y, x = _synthetic()
    r = orlen.nowcast(y, x, "2013-01")
    ev = orlen.evaluate({"test": r})
    row = ev[ev["period"] == "2014-2021"].iloc[0]
    assert row["rmse_ratio"] < 0.5 and row["dm_t"] > 2


def test_average_cracks_uses_daily_data_for_a_running_period():
    days = pd.bdate_range("2026-10-01", "2026-12-01")
    prices = pd.DataFrame({c: 1.0 for c in ["gasoline_nyh", "ulsd_nyh", "gasoline_usgc", "ulsd_usgc"]}, index=days) * 42.0
    prices["brent"] = 40.0
    prices.loc["2026-12-01", "brent"] = 100.0
    q = orlen.average_cracks(prices, "Q")
    expected = (40.0 * (len(days) - 1) + 100.0) / len(days)
    assert abs(q["brent"].iloc[-1] - expected) < 1e-9
    assert q["days"].iloc[-1] == len(days)


def test_shipped_data_load():
    margins, cee = orlen.load_orlen()
    assert margins.index[0] == pd.Period("2008-01", "M") and margins["refining_margin"].notna().sum() == 216
    assert cee.loc[pd.Period("2026Q3", "Q")] == 35.9
    prices = orlen.load_prices()
    assert set(prices.columns) == set(orlen.FRED_FILES)
