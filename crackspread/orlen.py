"""Nowcasting ORLEN's refining margin from public US product prices.

ORLEN published a monthly model refining margin from 2008 to 2025. In 2026 it replaced it with a quarterly
"CEE refining margin indicator" that includes the crude differential and freight. Between publications an
investor has no official number. This module asks whether free daily US product prices (EIA spot prices via
FRED) are enough to estimate the next published value as soon as the period ends.

The nowcast is ``last published value + beta' * change in monthly-average cracks``, where beta comes from an
expanding regression of past margin changes on past crack changes. European product prices (ARA diesel,
Eurobob) are not free, so US Gulf Coast or New York Harbor cracks stand in for them: the Atlantic basin trades
the same barrels, so changes move together even when levels differ.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import data, stats

ORLEN_DIR = Path("data") / "orlen"
FRED_DIR = Path("data") / "fred"
ORLEN_URL = "https://www.orlen.pl/content/dam/internet/orlen/pl/pl/relacje-inwestorskie/prezentacje/dane-makro/2026/3q26/Raport-pelny-dane-makro-3Q26.xlsx"
FRED_FILES = {
    # name: (file, FRED series, description)
    "brent": ("brent.csv", "DCOILBRENTEU", "Brent spot FOB ($/bbl)"),
    "gasoline_nyh": ("gasoline_nyh.csv", "DGASNYH", "Conventional gasoline, New York Harbor ($/gal)"),
    "ulsd_nyh": ("ulsd_nyh.csv", "DDFUELNYH", "Ultra-low-sulfur diesel, New York Harbor ($/gal)"),
    "gasoline_usgc": ("gasoline_usgc.csv", "DGASUSGULF", "Conventional gasoline, US Gulf Coast ($/gal)"),
    "ulsd_usgc": ("ulsd_usgc.csv", "DDFUELUSGULF", "Ultra-low-sulfur diesel, US Gulf Coast ($/gal)"),
}
SPECS = {
    "USGC": ["gasoline_crack_usgc", "diesel_crack_usgc", "brent"],
    "NYH": ["gasoline_crack_nyh", "diesel_crack_nyh", "brent"],
}
PERIODS = {"2014-2021": ("2014", "2021"), "2022-2025": ("2022", "2025"), "2014-2025": ("2014", "2025")}
MONTHS_PL = ["Styczeń", "Luty", "Marzec", "Kwiecień", "Maj", "Czerwiec", "Lipiec", "Sierpień", "Wrzesień", "Październik", "Listopad", "Grudzień"]
ROWS = {
    "Modelowa marża rafineryjna": "refining_margin",
    "Modelowa marża downstream": "downstream_margin",
    "Dyferencjał": "differential",
    "Dyferencjał Brent/URAL": "differential",
    "Cena ropy Brent": "brent_orlen",
}


# --------------------------------------------------------------------------------------------- data


def extract_workbook(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monthly model margins and quarterly CEE indicator from ORLEN's public macro-data workbook (needs openpyxl)."""
    import openpyxl

    sheet = openpyxl.load_workbook(path, data_only=True).active
    monthly, quarterly = [], []
    year, kind = None, None
    for row in sheet.iter_rows(values_only=True):
        if row[0] is None:
            continue
        label = str(row[0]).strip()
        header = re.match(r"Dane makro - średnia:\s*(\d{4})", label)
        if header:
            year, kind = int(header.group(1)), {"Styczeń": "M", "1Q": "Q"}.get(row[1])
            continue
        key = "cee_refining_index" if label.startswith("Wskaźnik Marży Rafineryjnej CEE") else ROWS.get(label)
        if key is None or year is None or kind is None:
            continue
        for i in range(12 if kind == "M" else 4):
            value = row[1 + i]
            if isinstance(value, (int, float)):
                if kind == "M":
                    monthly.append((f"{year}-{i + 1:02d}", key, float(value)))
                else:
                    quarterly.append((f"{year}Q{i + 1}", key, float(value)))
    m = pd.DataFrame(monthly, columns=["month", "series", "value"]).drop_duplicates(["month", "series"])
    q = pd.DataFrame(quarterly, columns=["quarter", "series", "value"]).drop_duplicates(["quarter", "series"])
    return m.pivot(index="month", columns="series", values="value"), q.pivot(index="quarter", columns="series", values="value")


def load_orlen(directory: Path = ORLEN_DIR) -> tuple[pd.DataFrame, pd.Series]:
    m = pd.read_csv(Path(directory) / "model_margins_monthly.csv", index_col="month")
    m.index = pd.PeriodIndex(m.index, freq="M")
    q = pd.read_csv(Path(directory) / "cee_refining_index_quarterly.csv", index_col="quarter")["cee_refining_index"].dropna()
    q.index = pd.PeriodIndex(q.index, freq="Q")
    return m.sort_index(), q.sort_index()


def load_prices(directory: Path = FRED_DIR) -> pd.DataFrame:
    """Daily spot prices in $/bbl."""
    cols = {}
    for name, (fname, _, _) in FRED_FILES.items():
        s = pd.read_csv(Path(directory) / fname, parse_dates=["date"]).set_index("date")["value"].astype(float).sort_index()
        cols[name] = s if name == "brent" else s * data.GAL_PER_BBL
    return pd.DataFrame(cols)


def download_prices(directory: Path = FRED_DIR, start: str = "2007-01-01") -> None:
    """Refresh the FRED snapshots (EIA spot prices, public domain)."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for fname, series, _ in FRED_FILES.values():
        raw = pd.read_csv(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}", na_values=".")
        raw = raw.rename(columns={"observation_date": "date", series: "value"}).dropna()
        raw[raw["date"] >= start].to_csv(directory / fname, index=False)


def average_cracks(prices: pd.DataFrame, freq: str = "M") -> pd.DataFrame:
    """Monthly (``M``) or quarterly (``Q``) averages of daily prices and cracks against Brent ($/bbl).

    Averages come straight from the daily data, so a period that is still running is the mean of the days so far.
    """
    rule = {"M": "MS", "Q": "QS"}[freq]
    m = prices.resample(rule).mean()
    m.index = m.index.to_period(freq)
    out = pd.DataFrame({"brent": m["brent"]})
    for hub in ("usgc", "nyh"):
        out[f"gasoline_crack_{hub}"] = m[f"gasoline_{hub}"] - m["brent"]
        out[f"diesel_crack_{hub}"] = m[f"ulsd_{hub}"] - m["brent"]
    out["days"] = prices["brent"].resample(rule).count().to_numpy()
    return out


def to_quarters(x: pd.Series) -> pd.Series:
    """Quarterly mean of a monthly series (ORLEN's quarterly figures are averages of its months)."""
    return x.groupby(x.index.asfreq("Q")).mean()


# --------------------------------------------------------------------------------------------- models


def change_betas(y: pd.Series, x: pd.DataFrame) -> pd.Series:
    """Least-squares betas of the change in ``y`` on the changes in ``x``, without a constant."""
    d = pd.concat([y.diff().rename("y"), x.diff()], axis=1).dropna()
    beta, *_ = np.linalg.lstsq(d[x.columns].to_numpy(), d["y"].to_numpy(), rcond=None)
    return pd.Series(beta, index=x.columns)


def nowcast(y: pd.Series, x: pd.DataFrame, start: str) -> pd.DataFrame:
    """Expanding-window nowcast of ``y_t`` at the end of period ``t``.

    The information set is ``y`` up to ``t-1`` (the last published value) and ``x`` up to ``t``. The betas are
    estimated only on periods before ``t``, so the target never enters its own forecast.
    """
    rows = []
    for t in y.index[y.index >= pd.Period(start, y.index.freq)]:
        past_y, past_x = y.loc[: t - 1], x.loc[: t - 1]
        beta = change_betas(past_y, past_x)
        change = float(beta @ (x.loc[t] - x.loc[t - 1]))
        rows.append({"period": t, "actual": y.loc[t], "last": y.loc[t - 1], "nowcast": y.loc[t - 1] + change})
    return pd.DataFrame(rows).set_index("period")


def evaluate(results: dict[str, pd.DataFrame], lags: int = 4) -> pd.DataFrame:
    """RMSE, MAE, Diebold-Mariano t against the last published value, and the share of correct directions."""
    rows = []
    for name, r in results.items():
        for label, (a, b) in PERIODS.items():
            s = r.loc[a:b]
            if s.empty:
                continue
            e_model, e_last = s["actual"] - s["nowcast"], s["actual"] - s["last"]
            moved = (s["actual"] - s["last"]) != 0
            hit = (np.sign(s["nowcast"] - s["last"]) == np.sign(s["actual"] - s["last"]))[moved].mean()
            t, _ = stats.diebold_mariano(e_model**2, e_last**2, lags=lags)
            rows.append(
                {
                    "model": name,
                    "period": label,
                    "n": len(s),
                    "rmse": float(np.sqrt((e_model**2).mean())),
                    "rmse_last": float(np.sqrt((e_last**2).mean())),
                    "rmse_ratio": float(np.sqrt((e_model**2).mean() / (e_last**2).mean())),
                    "mae": float(e_model.abs().mean()),
                    "dm_t": t,
                    "direction": float(hit),
                }
            )
    return pd.DataFrame(rows)


def level_residuals(y: pd.Series, x: pd.DataFrame) -> pd.Series:
    """Yearly mean residual of one static level regression, a check for changes in ORLEN's formula."""
    fit = stats.ols(y, x, lags=0, names=list(x.columns))
    fitted = fit["coef"]["const"] + x.to_numpy() @ np.array([fit["coef"][c] for c in x.columns])
    resid = y - fitted
    out = resid.groupby(resid.index.year).mean()
    out.index.name = "year"
    return out


def cee_nowcasts(margin_q: pd.Series, cee: pd.Series, cracks_q: pd.DataFrame, cols: list[str], until: str = "2025Q4") -> pd.DataFrame:
    """Nowcasts of the quarterly CEE indicator with betas from the old monthly model margin (aggregated to quarters)."""
    beta = change_betas(margin_q.loc[:until], cracks_q.loc[:until, cols])
    rows = []
    for t in cracks_q.index[cracks_q.index > pd.Period(cee.index[0], "Q")]:
        if t - 1 not in cee.index:
            continue
        change = float(beta @ (cracks_q.loc[t, cols] - cracks_q.loc[t - 1, cols]))
        rows.append({"quarter": t, "last_published": cee.loc[t - 1], "nowcast": cee.loc[t - 1] + change, "actual": cee.get(t, np.nan)})
    return pd.DataFrame(rows).set_index("quarter")


# --------------------------------------------------------------------------------------------- report


def run(out: Path, orlen_dir: Path = ORLEN_DIR, fred_dir: Path = FRED_DIR, start: str = "2014-01") -> dict:
    from . import report

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    margins, cee = load_orlen(orlen_dir)
    prices = load_prices(fred_dir)
    cracks = average_cracks(prices, "M")
    cracks_q = average_cracks(prices, "Q")
    y = margins["refining_margin"].dropna()
    y_q = to_quarters(y)

    results_m = {spec: nowcast(y, cracks.loc[y.index, cols], start) for spec, cols in SPECS.items()}
    results_q = {spec: nowcast(y_q, cracks_q.loc[y_q.index, cols], start[:4] + "Q1") for spec, cols in SPECS.items()}
    ev = pd.concat([evaluate(results_m).assign(freq="monthly"), evaluate(results_q, lags=2).assign(freq="quarterly")])
    ev.to_csv(out / "accuracy.csv", index=False)
    for spec in SPECS:
        results_m[spec].to_csv(out / f"nowcast_monthly_{spec.lower()}.csv")
        results_q[spec].to_csv(out / f"nowcast_quarterly_{spec.lower()}.csv")

    breaks = level_residuals(y.loc["2008":"2025"], cracks.loc[y.loc["2008":"2025"].index, SPECS["USGC"]]).rename("mean_residual")
    breaks.to_csv(out / "level_residuals_by_year.csv")

    cee_tab = pd.concat({spec: cee_nowcasts(y_q, cee, cracks_q, cols) for spec, cols in SPECS.items()}, names=["spec"]).reset_index()
    cee_tab.to_csv(out / "cee_nowcasts.csv", index=False)
    last_day = prices["brent"].dropna().index[-1].date()
    days_last_quarter = int(cracks_q["days"].iloc[-1])
    cracks_q = cracks_q.drop(columns="days")

    ret = load_equity()
    equity = None
    if ret is not None:
        nc_long = nowcast(y, cracks.loc[y.index, SPECS["USGC"]], "2011-01")
        equity = equity_tests(nc_long, ret, brent=prices["brent"], daily=load_equity(freq="D"))
    if equity is not None:
        equity[0].to_csv(out / "equity_regressions.csv", index=False)
        equity[1].to_csv(out / "equity_strategy.csv", index=False)

    figure(results_q["USGC"], cee, cee_tab[cee_tab["spec"] == "USGC"].set_index("quarter"), out / "orlen_nowcast.png", report)
    summary(ev, breaks, cee_tab, cracks_q, last_day, days_last_quarter, out / "summary.md", report, equity)
    return {"accuracy": ev, "cee": cee_tab}


def figure(rq: pd.DataFrame, cee: pd.Series, cee_now: pd.DataFrame, path: Path, report) -> None:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4))
    x = rq.index.to_timestamp()
    ax.plot(x, rq["actual"], color="#222222", lw=1.6, label="published model refining margin")
    ax.plot(x, rq["nowcast"], color="#d95f02", lw=1.2, ls="--", label="nowcast at quarter end (USGC cracks)")
    ax.plot(cee.index.to_timestamp(), cee.to_numpy(), "o-", color="#1b9e77", lw=1.6, ms=4, label="published CEE refining indicator (2026)")
    past, future = cee_now[cee_now["actual"].notna()], cee_now[cee_now["actual"].isna()]
    ax.plot(past.index.to_timestamp(), past["nowcast"], "o", mfc="none", color="#d95f02", ms=6, label="nowcast of the CEE indicator")
    if not future.empty:
        ax.plot(future.index.to_timestamp(), future["nowcast"], "D", color="#d95f02", ms=7, label="nowcast, not yet published")
        for t, v in future["nowcast"].items():
            ax.annotate(f"{v:.1f}", (t.to_timestamp(), v), textcoords="offset points", xytext=(8, -3), fontsize=8, color="#d95f02")
    ax.set_ylabel("USD/bbl", fontsize=8)
    report._style(ax, "ORLEN refining margin: published values and nowcasts, quarterly averages")
    ax.legend(fontsize=7, frameon=False, loc="upper left")
    report._save(fig, path)


def summary(ev, breaks, cee_tab, cracks_q, last_day, days, path: Path, report, equity=None) -> None:
    cols = {
        "model": "Cracks",
        "period": "Period",
        "n": "n",
        "rmse": "RMSE nowcast",
        "rmse_last": "RMSE last published",
        "rmse_ratio": "ratio",
        "dm_t": "DM t",
        "direction": "direction right",
    }
    digits = {"n": 0, "direction": "%"}
    lines = ["# ORLEN refining margin nowcast", ""]
    for freq in ("quarterly", "monthly"):
        lines += [f"## Accuracy, {freq} (USD/bbl; DM t > 0: nowcast more accurate)", "", report.fmt(ev[ev["freq"] == freq], cols, digits), ""]
    lines += ["## Mean residual of one static level regression, by year (formula changes show as jumps)", ""]
    lines += [report.fmt(breaks.reset_index(), {"year": "Year", "mean_residual": "Mean residual"}, {"year": 0}), ""]
    lines += ["## CEE refining indicator, 2026 (betas from the 2008-2025 model margin)", ""]
    cee_tab = cee_tab.assign(quarter=cee_tab["quarter"].astype(str))
    lines += [report.fmt(cee_tab, {"spec": "Cracks", "quarter": "Quarter", "last_published": "Previous quarter", "nowcast": "Nowcast", "actual": "Published"}, {}), ""]
    lines += [f"Prices run to {last_day}; the last quarter in the table averages the {days} trading days so far.", ""]
    lines += ["## Quarterly average prices and cracks (USD/bbl)", ""]
    q = cracks_q.loc["2025Q1":].copy()
    q.index = pd.Index(q.index.astype(str), name="quarter")
    q = q.reset_index()
    lines += [report.fmt(q, {c: c for c in q.columns}, {}), ""]
    if equity is None:
        lines += ["ORLEN share data not downloaded: run `crack orlen-download --equity` for the equity tests.", ""]
    else:
        regs, strat = equity
        lines += ["## ORLEN excess return over MSCI Poland (PLN) and the margin, monthly, Newey-West t", ""]
        lines += [report.fmt(regs, {"test": "Test", "period": "Period", "beta_pct_per_usd": "% per USD/bbl", "t": "t", "r2": "R2", "n": "n"}, {"r2": 3, "n": 0}), ""]
        lines += ["## Long ORLEN / short MSCI Poland for one month after a positive surprise (short after a negative one), 20 bp per switch", ""]
        lines += [
            report.fmt(
                strat,
                {"period": "Period", "ann_return": "Return", "ann_vol": "Volatility", "sharpe": "Sharpe", "hit": "Months up", "n": "n"},
                {"ann_return": "%", "ann_vol": "%", "hit": "%", "n": 0},
            ),
            "",
        ]
    Path(path).write_text("\n".join(lines))


# --------------------------------------------------------------------------------------------- ORLEN shares

EQUITY_DIR = Path("data") / "equity"
YAHOO = {"orlen": "PKN.WA", "msci_poland_usd": "EPOL", "usdpln": "PLN=X"}


def download_equity(directory: Path = EQUITY_DIR) -> None:
    """Daily adjusted closes from Yahoo Finance. Not redistributed: run this locally (the folder is git-ignored)."""
    import json
    import urllib.parse
    import urllib.request

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, symbol in YAHOO.items():
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?period1=946684800&period2=4102444800&interval=1d&events=div%2Csplit"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as fh:
            r = json.load(fh)["chart"]["result"][0]
        s = pd.Series(r["indicators"]["adjclose"][0]["adjclose"], index=pd.to_datetime(r["timestamp"], unit="s").normalize(), dtype=float)
        s = s.dropna().groupby(level=0).last()
        s.rename_axis("date").rename("value").to_csv(directory / f"{name}.csv")


def load_equity(directory: Path = EQUITY_DIR, freq: str = "M") -> pd.DataFrame | None:
    """Log returns (monthly ``M`` or daily ``D``) of ORLEN, of MSCI Poland in PLN, and ORLEN's excess return.

    Returns None if the prices have not been downloaded.
    """
    directory = Path(directory)
    if not all((directory / f"{n}.csv").exists() for n in YAHOO):
        return None
    s = {n: pd.read_csv(directory / f"{n}.csv", parse_dates=["date"]).set_index("date")["value"] for n in YAHOO}
    market = (s["msci_poland_usd"] * s["usdpln"].reindex(s["msci_poland_usd"].index, method="ffill")).dropna()
    px = pd.DataFrame({"orlen": s["orlen"], "market": market}).dropna()
    if freq == "M":
        px = px.resample("ME").last()
        px.index = px.index.to_period("M")
    ret = np.log(px).diff().dropna()
    ret["excess"] = ret["orlen"] - ret["market"]
    return ret


def split_month(excess_daily: pd.Series, first: int = 6) -> pd.DataFrame:
    """Excess return over the first ``first`` trading days of each month (ORLEN's old publication window) and the rest."""
    g = excess_daily.groupby(excess_daily.index.to_period("M"))
    return pd.DataFrame({"early": g.apply(lambda x: x.iloc[:first].sum()), "late": g.apply(lambda x: x.iloc[first:].sum())})


def equity_tests(nc: pd.DataFrame, ret: pd.DataFrame, brent: pd.Series | None = None, daily: pd.DataFrame | None = None, cost: float = 0.002) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Does the margin, or its nowcast surprise, line up with ORLEN's excess return this month or next month?

    ``surprise`` (nowcast minus last published value) is known at the end of month ``t``; ORLEN published the
    month-``t`` margin in the first days of ``t+1``; ``next_excess`` is the excess return over ``t+1``.
    """
    d = ret.join(nc, how="inner")
    d["change"] = d["actual"] - d["last"]
    d["surprise"] = d["nowcast"] - d["last"]
    d["next_excess"] = ret["excess"].shift(-1).reindex(d.index)
    controls = []
    if brent is not None:  # month-end oil price change, the predictor of Driesprong, Jacobsen and Maat (2008)
        eom = brent.dropna().resample("ME").last()
        eom.index = eom.index.to_period("M")
        d["brent_change"] = np.log(eom).diff().reindex(d.index) * 100
        controls = ["brent_change"]
    if daily is not None:
        parts = split_month(daily["excess"])
        d["next_first6"] = parts["early"].shift(-1).reindex(d.index)
        d["next_rest"] = parts["late"].shift(-1).reindex(d.index)
    rows = []
    tests = [
        ("excess", "change", [], "same month, published change"),
        ("excess", "surprise", [], "same month, nowcast surprise"),
        ("next_excess", "surprise", [], "next month, nowcast surprise"),
    ]
    if controls:
        tests.append(("next_excess", "surprise", controls, "next month, surprise with Brent change as control"))
    if daily is not None:
        tests += [("next_first6", "surprise", [], "next month, first 6 trading days"), ("next_rest", "surprise", [], "next month, remaining days")]
    for lhs, rhs, extra, label in tests:
        names = [rhs] + extra
        for period, (a, b) in {"2011-2025": ("2011", "2025"), "2011-2015": ("2011", "2015"), "2016-2021": ("2016", "2021"), "2022-2025": ("2022", "2025")}.items():
            s = d.loc[a:b, [lhs] + names].dropna()
            fit = stats.ols(s[lhs] * 100, s[names], lags=4, names=names)
            rows.append({"test": label, "period": period, "beta_pct_per_usd": fit["coef"][rhs], "t": fit["t"][rhs], "r2": fit["r2"], "n": fit["n"]})
    pos = np.sign(d["surprise"])
    gross = (pos * d["next_excess"]).dropna()
    net = gross - cost * pos.diff().abs().reindex(gross.index).fillna(1.0)
    strat = []
    for period, (a, b) in {"2011-2025": ("2011", "2025"), "2011-2018": ("2011", "2018"), "2019-2025": ("2019", "2025")}.items():
        x = net.loc[a:b]
        strat.append(
            {"period": period, "ann_return": x.mean() * 12, "ann_vol": x.std() * np.sqrt(12), "sharpe": x.mean() / x.std() * np.sqrt(12), "hit": (x > 0).mean(), "n": len(x)}
        )
    return pd.DataFrame(rows), pd.DataFrame(strat)
