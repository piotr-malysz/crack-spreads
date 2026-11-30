import pandas as pd

from crackspread import calendar, data


def test_eia_files_and_known_prices():
    lv = data.load_levels()
    assert lv.loc["2008-07-03", "cl"] == 145.29
    assert lv.loc["2020-04-20", "cl"] == -37.63
    assert abs(lv.loc["2024-04-05", "rb"] - 2.789 * 42) < 1e-9
    assert lv.index.is_monotonic_increasing


def test_wti_last_trading_days():
    assert calendar.wti_last_trade(2020, 4) == pd.Timestamp("2020-04-21")  # May 2020 contract, 25th a Saturday
    assert calendar.wti_last_trade(2020, 5) == pd.Timestamp("2020-05-19")  # 25th is Memorial Day
    assert calendar.wti_last_trade(2020, 9) == pd.Timestamp("2020-09-22")
    assert calendar.wti_last_trade(1990, 5) == pd.Timestamp("1990-05-22")


def test_mismatch_window():
    idx = pd.bdate_range("2020-09-18", "2020-10-02")
    m = calendar.mismatch(idx)
    assert not m.loc["2020-09-22"]
    assert m.loc["2020-09-23"] and m.loc["2020-09-30"]
    assert not m.loc["2020-10-01"]
