"""Unadjusted futures and spot prices from the EIA (in the repository) and roll-adjusted returns (downloaded, pinned).

Crack spreads need the actual price of each contract, so their levels come from the EIA's daily series of the
nearest NYMEX contract ("contract 1"), which the EIA published until 5 April 2024. Profit and loss of a position
needs returns that do not jump when the front contract rolls, so it comes from roll-adjusted generic futures.
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

GAL_PER_BBL = 42.0
EIA_DIR = Path("data") / "eia"
EIA_FILES = {
    # name: (file, EIA series, description, sha256)
    "cl": ("cl1.csv", "RCLC1", "NYMEX WTI crude oil futures, contract 1 ($/bbl)", "c59916f4146e0f0a27fc72b6af37112728f90b7db0b558413621227f02646f18"),
    "ho": ("ho1.csv", "EER_EPD2F_PE1_Y35NY_DPG", "NYMEX NY Harbor heating oil / ULSD futures, contract 1 ($/gal)", "1c92492d875fcbc1d54d405a7cabc54816097e5ad7d99135dd8fe705a5a84c23"),
    "rb": ("rb1.csv", "EER_EPMRR_PE1_Y35NY_DPG", "NYMEX NY Harbor RBOB gasoline futures, contract 1 ($/gal)", "3c416a3addcd2df3120597b81b01cc5f62c8a8b080ac8ad247f967220fbdcb61"),
    "wti_spot": ("wti_spot.csv", "RWTC", "WTI Cushing spot ($/bbl)", "da3dd3a62e2852bc98ca2c4330dddffd162ee282a7b8bd5c26f60533799c141b"),
    "brent_spot": ("brent_spot.csv", "RBRTE", "Brent spot FOB ($/bbl)", "1b4a4bbe521ee589ce1f520f12c2a83d4de16af9b61520ddff54e860307c38c1"),
}

PRICE_COMMIT = "6d886c6aa755ab28354ff99d95e2ed6f3ba872b6"
PRICE_URL = f"https://raw.githubusercontent.com/ArturSepp/TrendFollowingSystems/{PRICE_COMMIT}/src/trendfollowing/resources/futures/tf_system_data_prices.csv"
PRICE_SHA256 = "454c0292dea4d817526042ff10db9e7b35b6c5c1ebb210f97ca97a449a739ace"
PRICE_PATH = Path("data") / "tf_system_data_prices.csv"
GENERIC = {"cl": "CL1 Comdty", "rb": "XB1 Comdty", "ho": "HO1 Comdty"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_levels(directory: Path = EIA_DIR, check: bool = True) -> pd.DataFrame:
    """Daily prices; products converted to $/bbl."""
    cols = {}
    for name, (fname, _, _, digest) in EIA_FILES.items():
        path = Path(directory) / fname
        if check and sha256(path) != digest:
            raise ValueError(f"{path} does not match its recorded checksum")
        s = pd.read_csv(path, parse_dates=["date"]).set_index("date")["value"].astype(float).sort_index()
        cols[name] = s * GAL_PER_BBL if name in ("ho", "rb") else s
    return pd.DataFrame(cols)


def download_returns(path: Path = PRICE_PATH) -> Path:
    path = Path(path)
    if path.exists() and sha256(path) == PRICE_SHA256:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with urllib.request.urlopen(PRICE_URL, timeout=120) as response, open(tmp, "wb") as fh:
        shutil.copyfileobj(response, fh)
    if sha256(tmp) != PRICE_SHA256:
        tmp.unlink()
        raise ValueError("checksum mismatch for the futures price file")
    tmp.replace(path)
    return path


def load_returns(path: Path = PRICE_PATH) -> pd.DataFrame:
    """Daily simple returns of the roll-adjusted generic futures; a zero return (stale print) is kept as zero."""
    prices = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    prices = prices[list(GENERIC.values())].astype(float)
    prices.columns = list(GENERIC)
    prices = prices.where(prices > 0)
    r = prices / prices.shift(1) - 1.0
    return r.where(prices.notna() & prices.shift(1).notna())


def monthly(levels: pd.DataFrame) -> pd.DataFrame:
    """Monthly averages of daily prices (the convention of the oil price forecasting literature)."""
    m = levels.resample("ME").mean()
    return m.where(m > 0)


def log(x):
    return np.log(x.where(x > 0))
