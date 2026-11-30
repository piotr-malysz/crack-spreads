"""Do product spreads forecast the price of crude oil? (the Verleger hypothesis, Baumeister, Kilian and Zhou 2018)

Monthly averages of the front-month futures prices. The target is the log change of the WTI price over the next
``h`` months; the predictors are the log product spreads ``ln(RBOB) - ln(WTI)`` and ``ln(heating oil) - ln(WTI)``
of the current month. Every forecast is out of sample: the regression is re-estimated each month on targets that
are already known (expanding window, or a rolling ten-year window to allow the relation to change). The benchmark
is the no-change forecast. The same regressions with the product price or the spread itself as target show which
leg closes a wide spread.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as sps

from . import stats
from .data import log, monthly

HORIZONS = (1, 3, 6, 12, 24)


def panel(levels: pd.DataFrame) -> pd.DataFrame:
    m = monthly(levels[["cl", "rb", "ho"]].loc["1986-01-01":])
    out = pd.DataFrame({"cl": log(m.cl), "rb": log(m.rb), "ho": log(m.ho)})
    out["s_gas"] = out.rb - out.cl
    out["s_heat"] = out.ho - out.cl
    return out


def target(p: pd.DataFrame, h: int, leg: str = "cl") -> pd.Series:
    if leg == "spread_heat":
        x = p.s_heat
    elif leg == "spread_gas":
        x = p.s_gas
    else:
        x = p[leg]
    return x.shift(-h) - x


def pesaran_timmermann(actual, forecast) -> tuple[float, float]:
    """Success ratio of predicted signs and the Pesaran-Timmermann (1992) test of no directional skill (one-sided p)."""
    a, f = np.sign(np.asarray(actual)), np.sign(np.asarray(forecast))
    ok = (a != 0) & (f != 0)
    a, f = a[ok] > 0, f[ok] > 0
    n = len(a)
    sr = float((a == f).mean())
    pa, pf = a.mean(), f.mean()
    sr_star = pa * pf + (1 - pa) * (1 - pf)
    var_sr = sr_star * (1 - sr_star) / n
    var_star = ((2 * pa - 1) ** 2 * pf * (1 - pf) + (2 * pf - 1) ** 2 * pa * (1 - pa) + 4 * pa * pf * (1 - pa) * (1 - pf) / n) / n
    denom = var_sr - var_star
    stat = (sr - sr_star) / np.sqrt(denom) if denom > 0 else np.nan
    return sr, float(sps.norm.sf(stat)) if np.isfinite(stat) else np.nan


def recursive(p: pd.DataFrame, y: pd.Series, predictors, h: int, start: str, window: int | None = None) -> pd.DataFrame:
    """Out-of-sample forecasts from OLS re-estimated each month on observations whose target is already realized."""
    X = p[list(predictors)]
    rows = []
    dates = p.index
    for i, t in enumerate(dates):
        if t < pd.Timestamp(start) or not np.isfinite(y.iloc[i]) or X.iloc[i].isna().any():
            continue
        last_known = i - h  # target of month i-h ends in month i
        lo = 0 if window is None else max(0, last_known + 1 - window)
        Xt, yt = X.iloc[lo : last_known + 1], y.iloc[lo : last_known + 1]
        ok = Xt.notna().all(axis=1) & yt.notna()
        if ok.sum() < 36:
            continue
        A = np.column_stack([np.ones(ok.sum()), Xt[ok].to_numpy()])
        coef, *_ = np.linalg.lstsq(A, yt[ok].to_numpy(), rcond=None)
        rows.append((t, y.iloc[i], coef[0] + X.iloc[i].to_numpy() @ coef[1:]))
    return pd.DataFrame(rows, columns=["date", "actual", "forecast"]).set_index("date")


MODELS = {
    "heating oil spread": (("s_heat",), "1995-01-31", None),
    "heating oil spread, rolling 10y": (("s_heat",), "1995-01-31", 120),
    "both spreads": (("s_gas", "s_heat"), "2012-01-31", None),
    "both spreads, rolling 10y": (("s_gas", "s_heat"), "2012-01-31", 120),
}


def evaluate(levels: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    p = panel(levels)
    rows = []
    for h in horizons:
        y = target(p, h)
        for name, (preds, start, window) in MODELS.items():
            f = recursive(p, y, preds, h, start, window)
            if len(f) < 24:
                continue
            msfe_ratio = float(((f.actual - f.forecast) ** 2).mean() / (f.actual**2).mean())
            cw_t, cw_p = stats.clark_west(f.actual, np.zeros(len(f)), f.forecast, lags=max(h, 1))
            sr, pt_p = pesaran_timmermann(f.actual, f.forecast)
            rows.append({"horizon": h, "model": name, "from": f.index[0].strftime("%Y-%m"), "n": len(f), "msfe_ratio": msfe_ratio, "cw_t": cw_t, "cw_p": cw_p, "success": sr, "pt_p": pt_p})
    return pd.DataFrame(rows)


def adjustment(levels: pd.DataFrame, tradable: dict | None = None, horizons=HORIZONS) -> pd.DataFrame:
    """Full-sample slopes of each leg's future log change on today's log spread (Newey-West t).

    A negative slope for the spread means wide spreads narrow; the crude and product slopes show which price moves.
    The quoted front-month spread also jumps when the contracts roll (for gasoline, from winter to summer grade), so
    ``tradable`` (daily returns of a long spread position, per dollar of crude) gives the slope of what a futures
    position would actually have earned over the next ``h`` months.
    """
    p = panel(levels)
    rows = []
    for spread, product_leg, start, key in (("s_heat", "ho", "1986-01-01", "heating_oil"), ("s_gas", "rb", "2005-11-01", "gasoline")):
        q = p.loc[start:]
        earned = None
        if tradable is not None and key in tradable:
            m = tradable[key].resample("ME").sum(min_count=15)
            earned = m.reindex(q.index)
        for h in horizons:
            row = {"spread": "heating oil" if spread == "s_heat" else "gasoline", "horizon": h}
            for leg, name in (("cl", "crude"), (product_leg, "product"), ("spread_heat" if spread == "s_heat" else "spread_gas", "spread")):
                res = stats.ols(target(q, h, leg), q[spread], lags=max(h, 1) + 2, names=["s"])
                row[f"beta_{name}"], row[f"t_{name}"] = res["coef"]["s"], res["t"]["s"]
            row["n"] = res["n"]
            if earned is not None:
                fwd = earned[::-1].rolling(h, min_periods=h).sum()[::-1].shift(-1)
                res = stats.ols(fwd, q[spread], lags=max(h, 1) + 2, names=["s"])
                row["beta_tradable"], row["t_tradable"] = res["coef"]["s"], res["t"]["s"]
            rows.append(row)
    return pd.DataFrame(rows)
