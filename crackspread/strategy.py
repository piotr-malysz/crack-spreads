"""Trading crack spreads: mean reversion, seasonality, walk-forward parameter choice and costs.

One spread unit is one barrel of crude against the product barrels of the spread (``spreads.WEIGHTS``); a long
position buys the products and sells crude (buying the refining margin). Its daily P&L is the sum over legs of
weight x yesterday's price x today's roll-adjusted return, expressed as a return on capital equal to the one-year
average crude price. Each trade is sized at entry to 10% annualized ex-ante volatility, as a portfolio manager
would size a relative-value position. Positions are set at the close with information up to that close and earn
the next day's return.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import numpy as np
import pandas as pd

from .spreads import WEIGHTS

ANN = 252


@dataclass(frozen=True)
class Rule:
    lookback: int = 60
    entry: float = 1.5
    deseason: bool = True

    @property
    def name(self) -> str:
        return f"L={self.lookback}, k={self.entry}, {'deseasonalized' if self.deseason else 'raw'}"


GRID = tuple(Rule(lb, k, d) for lb, k, d in product((20, 60, 120, 250), (1.0, 1.5, 2.0), (False, True)))


def leg_returns(spread: str, levels: pd.DataFrame, returns: pd.DataFrame, crude: str = "cl") -> pd.DataFrame:
    """Daily return of one long spread unit, and its gross notional, both per dollar of crude notional."""
    w = WEIGHTS[spread]
    idx = levels.index.intersection(returns.index)
    lv = levels.loc[idx]
    # capital per spread unit: the one-year average crude price, so a collapse of crude itself (April 2020) does not
    # inflate percentage returns; a negative or near-zero print is replaced by the previous price for the notional
    crude_px = lv[crude].where(lv[crude] > 5.0).ffill()
    base = crude_px.rolling(250, min_periods=60).mean().shift(1)
    px = {k: (crude_px if k == "cl" else lv[k]).shift(1) for k in w}
    pnl = sum(w[k] * px[k] * returns.loc[idx, k] for k in w)
    gross = sum(abs(w[k]) * px[k] for k in w)
    ret = pnl / base
    sd = ret.ewm(halflife=20, min_periods=20).std().shift(1)
    return pd.DataFrame({"ret": ret, "gross": gross / base, "sd": sd}).dropna()


def seasonal_component(spread: pd.Series, min_years: int = 5) -> pd.Series:
    """Expected deviation of the spread from its trailing one-year mean in each calendar month, estimated each
    January from complete previous years only."""
    s = spread.dropna()
    dev = s - s.rolling(250, min_periods=200).mean()
    monthly = dev.resample("ME").mean()
    out = pd.Series(np.nan, index=s.index)
    for year in sorted(set(s.index.year)):
        past = monthly[monthly.index.year < year].dropna()
        if past.index.year.nunique() < min_years:
            continue
        prof = past.groupby(past.index.month).mean()
        mask = s.index.year == year
        out[mask] = prof.reindex(s.index[mask].month).to_numpy()
    return out


def zscore(spread: pd.Series, rule: Rule, seasonal: pd.Series | None = None) -> pd.Series:
    x = spread.dropna()
    if rule.deseason:
        x = x - seasonal.reindex(x.index)
    m = x.rolling(rule.lookback, min_periods=rule.lookback).mean()
    sd = x.rolling(rule.lookback, min_periods=rule.lookback).std()
    return (x - m) / sd


def positions(z: pd.Series, entry: float, frozen: pd.Series) -> pd.Series:
    """Short the spread above +entry, long below -entry, exit when z crosses zero; no change on frozen days."""
    zv = z.to_numpy()
    fr = frozen.reindex(z.index).fillna(False).to_numpy()
    pos = np.zeros(len(zv))
    p = 0.0
    for i, v in enumerate(zv):
        if not np.isfinite(v) or fr[i]:
            pos[i] = p
            continue
        if p == 0.0:
            if v > entry:
                p = -1.0
            elif v < -entry:
                p = 1.0
        elif (p < 0 and v <= 0.0) or (p > 0 and v >= 0.0):
            p = 0.0
        pos[i] = p
    return pd.Series(pos, index=z.index)


def seasonal_positions(spread: pd.Series, frozen: pd.Series, min_years: int = 5) -> pd.Series:
    """Hold the spread in the direction of its average change in the coming calendar month, estimated from past years."""
    s = spread.dropna()
    month_end = s.resample("ME").last()
    change = month_end.diff()
    pos = pd.Series(0.0, index=s.index)
    for year in sorted(set(s.index.year)):
        past = change[change.index.year < year].dropna()
        if past.index.year.nunique() < min_years:
            continue
        sign = np.sign(past.groupby(past.index.month).mean())
        mask = s.index.year == year
        pos[mask] = sign.reindex(s.index[mask].month).fillna(0.0).to_numpy()
    # the position for month m is set at the close of the last day of month m-1
    return pos.shift(-1).ffill().fillna(0.0)


def sized(pos: pd.Series, legs: pd.DataFrame, target_vol: float = 0.10) -> pd.Series:
    """Scale each trade at entry to ``target_vol`` annualized ex-ante volatility (EWMA, 20-day half-life) and keep
    that size until the position changes, so sizing adds no turnover inside a trade."""
    p = pos.reindex(legs.index).ffill().fillna(0.0).to_numpy()
    unit = (target_vol / np.sqrt(ANN) / legs.sd).to_numpy()
    out = np.zeros(len(p))
    size = 0.0
    for i in range(len(p)):
        if p[i] != 0.0 and (i == 0 or p[i] != p[i - 1]):
            size = unit[i] if np.isfinite(unit[i]) else 0.0
        out[i] = p[i] * size if p[i] != 0.0 else 0.0
    return pd.Series(out, index=legs.index)


def pnl(pos: pd.Series, legs: pd.DataFrame, cost_bp: float = 2.0, rolls_per_year: int = 12, target_vol: float | None = 0.10) -> pd.DataFrame:
    """Daily gross and net returns; with ``target_vol`` each trade is sized to that ex-ante volatility at entry."""
    p = pos.reindex(legs.index).ffill().fillna(0.0)
    if target_vol is not None:
        p = sized(p, legs, target_vol)
    held = p.shift(1).fillna(0.0)
    gross_ret = held * legs.ret
    trade_cost = 1e-4 * cost_bp * p.diff().abs().fillna(p.abs()) * legs.gross
    roll_cost = 1e-4 * cost_bp * 2 * rolls_per_year / ANN * held.abs() * legs.gross
    return pd.DataFrame({"pos": p, "gross": gross_ret, "net": gross_ret - trade_cost - roll_cost, "turnover": p.diff().abs().fillna(p.abs())})


def summary(r: pd.Series, pos: pd.Series | None = None) -> dict:
    r = r.dropna()
    sd = r.std()
    out = {"ann_return": r.mean() * ANN, "ann_vol": sd * np.sqrt(ANN), "sharpe": r.mean() / sd * np.sqrt(ANN) if sd > 0 else np.nan}
    scaled = r * (0.10 / (sd * np.sqrt(ANN))) if sd > 0 else r
    wealth = (1 + scaled).cumprod()
    out["max_dd_10vol"] = float((wealth / wealth.cummax() - 1).min())
    if pos is not None:
        p = pos.reindex(r.index).fillna(0.0)
        out["time_in_market"] = float((p != 0).mean())
        entries = ((p != 0) & (p.shift(1).fillna(0) != p)).sum()
        out["trades_per_year"] = entries / (len(p) / ANN)
    return out


def walk_forward(spread: pd.Series, frozen: pd.Series, legs: pd.DataFrame, seasonal: pd.Series, cost_bp: float, grid=GRID, train_years: int = 5, start_year: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Each January pick the rule with the best net Sharpe over the previous ``train_years`` years, trade it for a year."""
    runs = {rule: pnl(positions(zscore(spread, rule, seasonal), rule.entry, frozen), legs, cost_bp) for rule in grid}
    years = sorted(set(legs.index.year))
    first = start_year or years[0] + train_years
    chosen, pieces = [], []
    for y in years:
        if y < first:
            continue
        train = {rule: run.net[(run.index.year >= y - train_years) & (run.index.year < y)] for rule, run in runs.items()}
        scores = {rule: (x.mean() / x.std() if x.std() > 0 else -np.inf) for rule, x in train.items()}
        best = max(scores, key=scores.get)
        part = runs[best][runs[best].index.year == y]
        pieces.append(part)
        chosen.append({"year": y, "rule": best.name, "train_sharpe": scores[best] * np.sqrt(ANN)})
    return pd.concat(pieces), pd.DataFrame(chosen)


def grid_table(spread: pd.Series, frozen: pd.Series, legs: pd.DataFrame, seasonal: pd.Series, cost_bp: float, start: str, grid=GRID) -> pd.DataFrame:
    rows = []
    for rule in grid:
        run = pnl(positions(zscore(spread, rule, seasonal), rule.entry, frozen), legs, cost_bp).loc[start:]
        rows.append({"lookback": rule.lookback, "entry": rule.entry, "deseason": rule.deseason, **summary(run.net, run.pos), "sharpe_gross": summary(run.gross)["sharpe"]})
    return pd.DataFrame(rows)
