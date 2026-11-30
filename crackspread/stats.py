"""Regressions with robust standard errors and forecast-comparison tests."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats


def default_lags(n: int) -> int:
    return int(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)))


def _nw_meat(xe: np.ndarray, lags: int) -> np.ndarray:
    n = len(xe)
    s = xe.T @ xe
    for lag in range(1, lags + 1):
        g = xe[lag:].T @ xe[:-lag]
        s += (1.0 - lag / (lags + 1.0)) * (g + g.T)
    return s / n


def ols(y, x, lags: int | None = 0, names=None) -> dict:
    """OLS with heteroskedasticity-robust (``lags=0``, HC1) or Newey-West (``lags>0``) standard errors.

    ``x`` excludes the constant, which is added as the first coefficient.
    """
    y = np.asarray(y, float)
    x = np.asarray(x, float)
    if x.ndim == 1:
        x = x[:, None]
    ok = np.isfinite(y) & np.isfinite(x).all(axis=1)
    y, x = y[ok], x[ok]
    n = len(y)
    X = np.column_stack([np.ones(n), x])
    k = X.shape[1]
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ coef
    bread = np.linalg.inv(X.T @ X / n)
    lags = default_lags(n) if lags is None else lags
    meat = _nw_meat(X * e[:, None], lags)
    cov = bread @ meat @ bread / n
    if lags == 0:
        cov *= n / (n - k)
    se = np.sqrt(np.diag(cov))
    t = coef / se
    r2 = 1.0 - (e @ e) / ((y - y.mean()) @ (y - y.mean()))
    names = ["const"] + list(names or [f"x{i}" for i in range(1, k)])
    return {"coef": dict(zip(names, coef)), "se": dict(zip(names, se)), "t": dict(zip(names, t)), "p": dict(zip(names, 2 * stats.norm.sf(np.abs(t)))), "r2": float(r2), "n": int(n)}


def mean_test(x, lags: int | None = None) -> tuple[float, float, float]:
    """Mean, Newey-West t-statistic and two-sided p-value."""
    out = ols(np.asarray(x, float), np.empty((len(x), 0)), lags=lags)
    return out["coef"]["const"], out["t"]["const"], out["p"]["const"]


def diebold_mariano(loss_a, loss_b, lags: int = 4) -> tuple[float, float]:
    """t-statistic of mean(loss_b - loss_a); positive means ``a`` is more accurate."""
    d = np.asarray(loss_b, float) - np.asarray(loss_a, float)
    _, t, p = mean_test(d[np.isfinite(d)], lags=lags)
    return t, p


def clark_west(actual, benchmark, model, lags: int = 4) -> tuple[float, float]:
    """Clark and West (2007) test that a larger model does not improve on a nested benchmark (one-sided p)."""
    a, b, m = (np.asarray(v, float) for v in (actual, benchmark, model))
    f = (a - b) ** 2 - ((a - m) ** 2 - (b - m) ** 2)
    _, t, _ = mean_test(f[np.isfinite(f)], lags=lags)
    return t, float(stats.norm.sf(t))


def r2_oos(actual, benchmark, model) -> float:
    a, b, m = (np.asarray(v, float) for v in (actual, benchmark, model))
    return float(1.0 - ((a - m) ** 2).sum() / ((a - b) ** 2).sum())
