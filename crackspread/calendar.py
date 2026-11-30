"""Which contract month each "contract 1" series refers to.

NYMEX WTI stops trading three business days before the 25th calendar day of the month before delivery (four if the
25th is not a business day); RBOB and heating oil/ULSD trade until the last business day of that month. Between the
two dates contract 1 of crude already refers to the next delivery month while the products do not, so a crack spread
built from the three contract-1 series mixes delivery months. Those days are flagged and signals are not updated on
them. US federal holidays plus Good Friday approximate the exchange calendar; an error of a day only moves a flag.
"""

from __future__ import annotations

import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay


class ExchangeCalendar(AbstractHolidayCalendar):
    rules = [r for r in USFederalHolidayCalendar.rules if r.name not in ("Columbus Day", "Veterans Day")] + [GoodFriday]


BDAY = CustomBusinessDay(calendar=ExchangeCalendar())


def wti_last_trade(year: int, month: int) -> pd.Timestamp:
    """Last trading day of the WTI contract that delivers in the month after ``month`` of ``year``."""
    day25 = pd.Timestamp(year, month, 25)
    if BDAY.is_on_offset(day25):
        return day25 - 3 * BDAY
    return day25 - 4 * BDAY


def mismatch(index: pd.DatetimeIndex) -> pd.Series:
    """True on days after the WTI expiry and up to the end of that month (crude and products in different months)."""
    idx = pd.DatetimeIndex(index)
    ltd = {}
    flags = []
    for d in idx:
        key = (d.year, d.month)
        if key not in ltd:
            ltd[key] = wti_last_trade(*key)
        flags.append(d > ltd[key])
    return pd.Series(flags, index=idx)
