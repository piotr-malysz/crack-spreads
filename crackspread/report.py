"""Run every analysis and write tables, figures and ``results/summary.md``."""

from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import forecast, spreads, stats  # noqa: E402
from . import strategy as st  # noqa: E402

COLORS = {"gasoline": "#f47230", "heating_oil": "#257de0", "321": "#00b894", "brent": "#ee7fac", "grey": "#8a8a8a"}
MAIN = st.Rule(lookback=60, entry=2.0, deseason=True)
OOS_START = {"gasoline": "2011-01-01", "heating_oil": "1992-01-01", "321": "2011-01-01"}
SUBPERIODS = {
    "gasoline": {"2011-2017": ("2011-01-01", "2017-12-31"), "2018-2024": ("2018-01-01", "2024-04-05")},
    "321": {"2011-2017": ("2011-01-01", "2017-12-31"), "2018-2024": ("2018-01-01", "2024-04-05")},
    "heating_oil": {"1992-2004": ("1992-01-01", "2004-12-31"), "2005-2014": ("2005-01-01", "2014-12-31"), "2015-2024": ("2015-01-01", "2024-04-05")},
}


def _style(ax, title=None):
    ax.grid(True, color="#e6e6e6", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#9c9c9c")
    ax.tick_params(colors="#555555", labelsize=8)
    if title:
        ax.set_title(title, fontsize=10, loc="left", color="#222222")


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def fmt(df: pd.DataFrame, cols: dict, digits: dict | None = None) -> str:
    digits = digits or {}
    lines = ["| " + " | ".join(cols.values()) + " |", "|" + "|".join(["---"] + ["---:"] * (len(cols) - 1)) + "|"]
    for _, row in df.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if isinstance(v, (str, bool, np.bool_)):
                cells.append(str(v))
            elif pd.isna(v):
                cells.append("")
            else:
                d = digits.get(c, 2)
                cells.append(f"{v:.1%}" if d == "%" else f"{v:.{d}f}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def seasonality(s: pd.DataFrame, legs: dict) -> pd.DataFrame:
    """Calendar-month profile of the quoted spread level and of what a long futures spread position earned."""
    rows = []
    for name in spreads.SPREADS:
        prof = spreads.seasonal_profile(s[name])
        earned = legs[name].ret.resample("ME").sum(min_count=15).dropna()
        g = earned.groupby(earned.index.month)
        for m in range(1, 13):
            rows.append({"spread": name, "month": m, "level_dev": prof.loc[m, "mean"], "level_t": prof.loc[m, "t"], "earned_pct": 100 * g.mean().get(m, np.nan), "earned_t": g.mean().get(m, np.nan) / (g.std().get(m, np.nan) / np.sqrt(g.count().get(m, 1)))})
    return pd.DataFrame(rows)


def carry(levels: pd.DataFrame, returns: pd.DataFrame, s: pd.DataFrame) -> pd.DataFrame:
    """Where the P&L of holding one spread unit long came from: change of the quoted spread vs rolling the legs.

    On days when no contract rolls, the roll-adjusted P&L equals the change of the quoted spread; the difference
    accumulates on roll days and is the roll yield (positive when product curves are more backwardated than crude).
    """
    rows = []
    crude_px = levels.cl.where(levels.cl > 5.0).ffill()
    for name in spreads.SPREADS:
        w = spreads.WEIGHTS[name]
        idx = levels.index.intersection(returns.index)
        pnl = sum(w[k] * (crude_px if k == "cl" else levels[k]).shift(1).loc[idx] * returns.loc[idx, k] for k in w)
        for period, (a, b) in {"all": (OOS_START[name], "2024-04-05"), **SUBPERIODS[name]}.items():
            x = pnl.loc[a:b].dropna()
            q = s[name].loc[x.index[0] - pd.Timedelta(days=7) : b].dropna()
            q0 = q.loc[: x.index[0]].iloc[-2] if len(q.loc[: x.index[0]]) > 1 else q.iloc[0]
            years = len(x) / 252
            total = x.sum()
            quoted = q.iloc[-1] - q0
            rows.append({"spread": name, "period": period, "years": years, "pnl_per_year": total / years, "quoted_change_per_year": quoted / years, "roll_yield_per_year": (total - quoted) / years})
    return pd.DataFrame(rows)


def trading(s: pd.DataFrame, legs: dict, cost_bp: float) -> dict:
    out = {"main": [], "grid": [], "walk": [], "chosen": [], "costs": [], "decomp": []}
    for name in spreads.SPREADS:
        sp = s[name].dropna()
        fr = s.mismatch.reindex(sp.index)
        seas = st.seasonal_component(sp)
        start = OOS_START[name]
        lg = legs[name]
        bh = lg.ret.loc[start:]
        runs = {
            "mean reversion (L=60, k=2, deseasonalized)": st.pnl(st.positions(st.zscore(sp, MAIN, seas), MAIN.entry, fr), lg, cost_bp),
            "seasonal rule": st.pnl(st.seasonal_positions(sp, fr), lg, cost_bp),
        }
        wf, chosen = st.walk_forward(sp, fr, lg, seas, cost_bp)
        runs["mean reversion, walk-forward choice"] = wf
        chosen["spread"] = name
        out["chosen"].append(chosen)
        for label, run in runs.items():
            for period, (a, b) in {"all": (start, None), **SUBPERIODS[name], "all, without Mar-May 2020": (start, None)}.items():
                x = run.loc[a:b]
                if period.startswith("all, without"):
                    x = x[(x.index < "2020-03-01") | (x.index > "2020-05-31")]
                if len(x) < 250:
                    continue
                summ = st.summary(x.net, x.pos)
                _, t, _ = stats.mean_test(x.net.to_numpy(), lags=10)
                out["main"].append({"spread": name, "strategy": label, "period": period, **summ, "t": t, "sharpe_gross": st.summary(x.gross)["sharpe"]})
            x = run.loc[start:]
            span = stats.ols(x.net, bh.reindex(x.index), lags=10, names=["bh"])
            held = x.pos.shift(1).fillna(0)
            out["decomp"].append(
                {
                    "spread": name,
                    "strategy": label,
                    "alpha_ann": span["coef"]["const"] * 252,
                    "alpha_t": span["t"]["const"],
                    "beta_bh": span["coef"]["bh"],
                    "long_share": float((held > 0).mean()),
                    "short_share": float((held < 0).mean()),
                    "sharpe_long_legs": st.summary(x.gross.where(held > 0, 0.0))["sharpe"],
                    "sharpe_short_legs": st.summary(x.gross.where(held < 0, 0.0))["sharpe"],
                }
            )
        for period, (a, b) in {"all": (start, None), **SUBPERIODS[name]}.items():
            x = bh.loc[a:b]
            out["main"].append({"spread": name, "strategy": "buy and hold the spread", "period": period, **st.summary(x), "t": stats.mean_test(x.to_numpy(), lags=10)[1], "sharpe_gross": st.summary(x)["sharpe"]})
        g = st.grid_table(sp, fr, lg, seas, cost_bp, start)
        g["spread"] = name
        out["grid"].append(g)
        wf_net = wf.loc[start:]
        out["walk"].append({"spread": name, **st.summary(wf_net.net, wf_net.pos)})
        for c in (0.0, 2.0, 5.0, 10.0):
            run = st.pnl(st.positions(st.zscore(sp, MAIN, seas), MAIN.entry, fr), lg, c).loc[start:]
            out["costs"].append({"spread": name, "cost_bp": c, "sharpe": st.summary(run.net)["sharpe"]})
    return {k: (pd.concat(v) if k in ("grid", "chosen") else pd.DataFrame(v)) for k, v in out.items()}


def run(levels: pd.DataFrame, returns: pd.DataFrame, out: Path, cost_bp: float = 2.0) -> dict:
    warnings.simplefilter("ignore")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    s = spreads.build(levels)
    sb = spreads.build(levels, crude="brent_spot")
    legs = {name: st.leg_returns(name, levels, returns) for name in spreads.SPREADS}
    periods = {"1986-2004": ("1986-07-01", "2004-12-31"), "2005-2014": ("2005-10-03", "2014-12-31"), "2015-2024": ("2015-01-01", "2024-04-05"), "all": ("1986-07-01", "2024-04-05")}
    tables = {
        "unit_roots": spreads.unit_roots(s, periods).assign(crude="WTI"),
        "unit_roots_brent": spreads.unit_roots(sb, periods).assign(crude="Brent"),
        "johansen": spreads.johansen(levels, {k: v for k, v in periods.items() if k != "1986-2004"} | {"all": ("2005-10-03", "2024-04-05")}),
        "seasonality": seasonality(s, legs),
        "adjustment": forecast.adjustment(levels, {k: legs[k].ret for k in ("gasoline", "heating_oil")}),
        "forecast_crude": forecast.evaluate(levels),
    }
    tables["johansen"] = tables["johansen"][[c for c in tables["johansen"].columns if not c.startswith("beta_")]]
    tables["carry"] = carry(levels, returns, s)
    tr = trading(s, legs, cost_bp)
    tables |= {f"trading_{k}": v for k, v in tr.items()}
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)
    figures(s, sb, legs, tables, out, cost_bp)
    summary(tables, out)
    return tables


def figures(s, sb, legs, tables, out: Path, cost_bp: float):
    fig, axes = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
    w = s.loc["2005-10-01":].resample("W-FRI").last()
    for name in spreads.SPREADS:
        axes[0].plot(w.index, w[name], color=COLORS[name], linewidth=1.1, label=spreads.LABELS[name])
    axes[0].set_ylabel("$/bbl", fontsize=8)
    axes[0].legend(frameon=False, fontsize=8, ncol=3)
    _style(axes[0], "NYMEX crack spreads against WTI (front-month contracts, weekly)")
    wb = sb.loc["2005-10-01":].resample("W-FRI").last()
    axes[1].plot(w.index, w["321"], color=COLORS["321"], linewidth=1.1, label="3-2-1 against WTI futures")
    axes[1].plot(wb.index, wb["321"], color=COLORS["brent"], linewidth=1.1, label="3-2-1 against Brent spot")
    axes[1].set_ylabel("$/bbl", fontsize=8)
    axes[1].legend(frameon=False, fontsize=8)
    _style(axes[1], "The same products against Brent: the 2011-2014 WTI discount widened the WTI crack")
    _save(fig, out / "spreads.png")

    seas = tables["seasonality"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
    months = np.arange(1, 13)
    for name in ("gasoline", "heating_oil"):
        g = seas[seas.spread == name]
        axes[0].plot(months, g.level_dev, color=COLORS[name], marker="o", markersize=4, linewidth=1.6, label=spreads.LABELS[name])
        axes[1].bar(months + (-0.2 if name == "gasoline" else 0.2), g.earned_pct, width=0.38, color=COLORS[name], label=spreads.LABELS[name])
    for ax in axes:
        ax.axhline(0, color="#9c9c9c", linewidth=0.8)
        ax.set_xticks(months, ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"])
    axes[0].set_ylabel("$/bbl vs trailing 12-month mean", fontsize=8)
    axes[1].set_ylabel("% of crude notional per month", fontsize=8)
    axes[0].legend(frameon=False, fontsize=8)
    _style(axes[0], "Quoted spread: strong seasonal swing")
    _style(axes[1], "What a long futures spread earned in that month")
    _save(fig, out / "seasonality.png")

    main = tables["trading_main"]
    fig, ax = plt.subplots(figsize=(11, 3.8))
    for name in spreads.SPREADS:
        lg = legs[name]
        sp = s[name].dropna()
        run = st.pnl(st.positions(st.zscore(sp, MAIN, st.seasonal_component(sp)), MAIN.entry, s.mismatch.reindex(sp.index)), lg, cost_bp).loc[OOS_START[name] :]
        scale = 0.10 / (run.net.std() * np.sqrt(252))
        ax.plot(run.index, (1 + scale * run.net).cumprod(), color=COLORS[name], linewidth=1.4, label=f"{spreads.LABELS[name]} (SR {main[(main.spread == name) & (main.period == 'all') & main.strategy.str.startswith('mean reversion (')].sharpe.iloc[0]:.2f})")
    bh = legs["321"].ret.loc[OOS_START["321"] :]
    ax.plot(bh.index, (1 + bh * 0.10 / (bh.std() * np.sqrt(252))).cumprod(), color=COLORS["321"], linewidth=1.0, linestyle="--", label="3-2-1 crack, buy and hold (10% vol)")
    ax.axhline(1, color="#9c9c9c", linewidth=0.8)
    ax.set_yscale("log")
    ax.set_ylabel("growth of 1 at 10% vol", fontsize=8)
    ax.legend(frameon=False, fontsize=8)
    _style(ax, f"Mean reversion rule (60-day z-score, entry 2, deseasonalized, 10% vol per trade), net of {cost_bp:g} bp per leg")
    _save(fig, out / "trading.png")

    grid = tables["trading_grid"]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.4), sharey=True)
    for ax, name in zip(axes, spreads.SPREADS):
        g = grid[grid.spread == name]
        for d, c, lab in ((False, COLORS["grey"], "raw"), (True, COLORS[name], "deseasonalized")):
            x = g[g.deseason == d]
            ax.scatter(x.lookback * (0.93 if d else 1.07), x.sharpe, color=c, s=30, label=lab, edgecolor="white", linewidth=1)
        ax.axhline(0, color="#9c9c9c", linewidth=0.8)
        ax.set_xscale("log")
        ax.set_xticks([20, 60, 120, 250], ["20", "60", "120", "250"])
        ax.set_xlabel("lookback (days)", fontsize=8)
        _style(ax, spreads.LABELS[name])
    axes[0].set_ylabel("net Sharpe ratio", fontsize=8)
    axes[0].legend(frameon=False, fontsize=7)
    _save(fig, out / "trading_grid.png")


def summary(tables: dict, out: Path):
    parts = ["# Results", ""]
    u = pd.concat([tables["unit_roots"], tables["unit_roots_brent"]])
    parts += ["## Unit roots and half-lives (weekly)", "", fmt(u, {"crude": "Crude", "spread": "Spread", "period": "Period", "weeks": "weeks", "mean": "mean $/bbl", "sd": "sd", "adf_stat": "ADF", "adf_p": "ADF p", "kpss_stat": "KPSS", "kpss_p": "KPSS p", "half_life_weeks": "half-life (weeks)"}, {"weeks": 0, "adf_p": 3, "kpss_p": 3, "half_life_weeks": 1}), ""]
    j = tables["johansen"]
    parts += ["## Johansen trace tests, log WTI, RBOB, heating oil (weekly)", "", fmt(j, {"period": "Period", "weeks": "weeks", "trace_r0": "trace r=0", "crit95_r0": "5% crit", "trace_r1": "trace r<=1", "crit95_r1": "5% crit", "trace_r2": "trace r<=2", "crit95_r2": "5% crit", "rank": "rank"}, {"weeks": 0, "rank": 0}), ""]
    parts += ["## Seasonality: quoted level vs earned", "", fmt(tables["seasonality"], {"spread": "Spread", "month": "Month", "level_dev": "level dev $/bbl", "level_t": "t", "earned_pct": "earned %", "earned_t": "t"}, {"month": 0}), ""]
    parts += ["## Which leg closes a wide spread (full sample, Newey-West t)", "", fmt(tables["adjustment"], {"spread": "Spread", "horizon": "months", "beta_crude": "crude", "t_crude": "t", "beta_product": "product", "t_product": "t", "beta_spread": "spread", "t_spread": "t", "beta_tradable": "futures P&L", "t_tradable": "t", "n": "n"}, {"horizon": 0, "n": 0}), ""]
    parts += ["## Do product spreads forecast WTI? (out of sample)", "", fmt(tables["forecast_crude"], {"horizon": "months", "model": "Model", "from": "from", "n": "n", "msfe_ratio": "MSFE vs no change", "cw_t": "CW t", "cw_p": "CW p", "success": "sign hit", "pt_p": "PT p"}, {"horizon": 0, "n": 0, "msfe_ratio": 3, "cw_p": 3, "success": "%", "pt_p": 3}), ""]
    parts += ["## Where buying the spread earned its return ($/bbl per year)", "", fmt(tables["carry"], {"spread": "Spread", "period": "Period", "years": "years", "pnl_per_year": "P&L", "quoted_change_per_year": "quoted spread change", "roll_yield_per_year": "roll yield"}, {"years": 1}), ""]
    parts += ["## Trading", "", fmt(tables["trading_main"], {"spread": "Spread", "strategy": "Strategy", "period": "Period", "sharpe": "SR net", "sharpe_gross": "SR gross", "t": "t", "ann_return": "ann. return", "ann_vol": "ann. vol", "max_dd_10vol": "max DD @10%", "time_in_market": "in market", "trades_per_year": "trades/yr"}, {"ann_return": "%", "ann_vol": "%", "max_dd_10vol": "%", "time_in_market": "%", "trades_per_year": 1}), ""]
    parts += ["## Trading: alpha against buy and hold, long and short legs", "", fmt(tables["trading_decomp"], {"spread": "Spread", "strategy": "Strategy", "alpha_ann": "alpha/yr", "alpha_t": "t", "beta_bh": "beta", "long_share": "long", "short_share": "short", "sharpe_long_legs": "SR long legs", "sharpe_short_legs": "SR short legs"}, {"alpha_ann": "%", "long_share": "%", "short_share": "%"}), ""]
    parts += ["## Trading: rule grid", "", fmt(tables["trading_grid"], {"spread": "Spread", "lookback": "lookback", "entry": "entry", "deseason": "deseasonalized", "sharpe": "SR net", "sharpe_gross": "SR gross", "trades_per_year": "trades/yr"}, {"lookback": 0, "entry": 1, "trades_per_year": 1}), ""]
    parts += ["## Trading: cost sensitivity (main rule)", "", fmt(tables["trading_costs"], {"spread": "Spread", "cost_bp": "bp per leg", "sharpe": "SR net"}, {"cost_bp": 0}), ""]
    (out / "summary.md").write_text("\n".join(parts))
