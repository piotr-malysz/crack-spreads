"""Crack spreads and their statistical properties.

All spreads are in $/bbl of crude:

* gasoline crack: RBOB - WTI
* heating oil (diesel) crack: heating oil/ULSD - WTI
* 3-2-1 crack: (2 x RBOB + 1 x heating oil - 3 x WTI) / 3, the benchmark refining margin

Brent-based versions use the EIA Brent spot price in place of WTI futures.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller, kpss
from statsmodels.tsa.vector_ar.vecm import coint_johansen

from .calendar import mismatch

SPREADS = ("gasoline", "heating_oil", "321")
LABELS = {"gasoline": "Gasoline crack", "heating_oil": "Heating oil crack", "321": "3-2-1 crack"}
# barrels of each leg per barrel of crude in one spread unit
WEIGHTS = {"gasoline": {"cl": -1.0, "rb": 1.0}, "heating_oil": {"cl": -1.0, "ho": 1.0}, "321": {"cl": -1.0, "rb": 2 / 3, "ho": 1 / 3}}


def build(levels: pd.DataFrame, crude: str = "cl") -> pd.DataFrame:
    """Daily spreads on days where every leg has a price, plus the delivery-month mismatch flag."""
    out = {}
    for name, w in WEIGHTS.items():
        legs = {k: levels[crude if k == "cl" else k] for k in w}
        frame = pd.DataFrame(legs).dropna()
        out[name] = sum(w[k] * frame[k] for k in w)
    s = pd.DataFrame(out)
    s["mismatch"] = mismatch(s.index).to_numpy() if crude == "cl" else False
    return s


def seasonal_profile(spread: pd.Series) -> pd.DataFrame:
    """Average spread by calendar month, as a deviation from its own 12-month centred moving average."""
    m = spread.resample("ME").mean().dropna()
    dev = m - m.rolling(12, center=True).mean()
    g = dev.groupby(dev.index.month)
    return pd.DataFrame({"mean": g.mean(), "t": g.mean() / (g.std() / np.sqrt(g.count())), "years": g.count()})


def half_life(x: pd.Series) -> float:
    """Half-life (in observations) of an AR(1) fitted to a series: log(0.5) / log(phi)."""
    x = x.dropna().to_numpy()
    y, z = x[1:], x[:-1]
    z = z - z.mean()
    phi = float(z @ (y - y.mean()) / (z @ z))
    return float(np.log(0.5) / np.log(phi)) if 0 < phi < 1 else float("inf")


def unit_roots(spreads: pd.DataFrame, periods: dict) -> pd.DataFrame:
    """ADF (H0 unit root) and KPSS (H0 stationary) on weekly spreads, and the AR(1) half-life in weeks."""
    rows = []
    for name in SPREADS:
        for label, (a, b) in periods.items():
            w = spreads[name].loc[a:b].resample("W-FRI").last().dropna()
            if len(w) < 104:
                continue
            adf = adfuller(w, autolag="AIC")
            kp = kpss(w, regression="c", nlags="auto")
            rows.append({"spread": name, "period": label, "weeks": len(w), "mean": w.mean(), "sd": w.std(), "adf_stat": adf[0], "adf_p": adf[1], "kpss_stat": kp[0], "kpss_p": kp[1], "half_life_weeks": half_life(w)})
    return pd.DataFrame(rows)


def johansen(levels: pd.DataFrame, periods: dict, legs=("cl", "rb", "ho")) -> pd.DataFrame:
    """Johansen trace tests on weekly log prices, and the normalized cointegrating vector of the first relation."""
    rows = []
    for label, (a, b) in periods.items():
        w = np.log(levels[list(legs)].loc[a:b].resample("W-FRI").last().dropna())
        if len(w) < 104:
            continue
        res = coint_johansen(w.to_numpy(), det_order=0, k_ar_diff=2)
        vec = res.evec[:, 0] / res.evec[0, 0]
        row = {"period": label, "weeks": len(w)}
        for r in range(len(legs)):
            row[f"trace_r{r}"] = res.lr1[r]
            row[f"crit95_r{r}"] = res.cvt[r, 1]
        row["rank"] = int((res.lr1 > res.cvt[:, 1]).cumprod().sum())
        for k, leg in enumerate(legs):
            row[f"beta_{leg}"] = vec[k]
        rows.append(row)
    return pd.DataFrame(rows)


def rolling_half_life(spread: pd.Series, years: int = 3) -> pd.Series:
    """Half-life in trading days of daily deviations, re-estimated each month on the previous ``years`` years."""
    s = spread.dropna()
    ends = s.resample("ME").last().index
    out = {}
    for e in ends:
        w = s.loc[e - pd.DateOffset(years=years) : e]
        if len(w) > 200 * years:
            out[e] = half_life(w)
    return pd.Series(out)
