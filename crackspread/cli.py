from __future__ import annotations

import argparse
from pathlib import Path

from . import data, orlen, report


def main(argv=None):
    ap = argparse.ArgumentParser(prog="crack", description="Crack spreads: mean reversion, trading and forecasting crude.")
    ap.add_argument("--returns", default=str(data.PRICE_PATH))
    ap.add_argument("--eia", default=str(data.EIA_DIR))
    ap.add_argument("--out", default="results")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("download", help="download the pinned roll-adjusted futures prices (EIA prices ship with the repository)")
    run = sub.add_parser("run", help="all analyses, tables and figures")
    sub.add_parser("orlen", help="nowcast of ORLEN's refining margin from public US product prices")
    dl = sub.add_parser("orlen-download", help="refresh the FRED price snapshots used by the ORLEN nowcast")
    dl.add_argument("--equity", action="store_true", help="also download ORLEN and MSCI Poland prices from Yahoo Finance (not redistributed)")
    run.add_argument("--cost-bp", type=float, default=2.0, help="cost per leg and side, in bp of notional")
    args = ap.parse_args(argv)
    if args.command == "download":
        print(data.download_returns(Path(args.returns)))
        return
    if args.command == "orlen-download":
        orlen.download_prices()
        print(orlen.FRED_DIR)
        if args.equity:
            orlen.download_equity()
            print(orlen.EQUITY_DIR)
        return
    if args.command == "orlen":
        orlen.run(Path(args.out) / "orlen")
        print(f"results written to {Path(args.out) / 'orlen'}")
        return
    levels = data.load_levels(Path(args.eia))
    returns = data.load_returns(data.download_returns(Path(args.returns)))
    report.run(levels, returns, Path(args.out), cost_bp=args.cost_bp)
    print(f"results written to {args.out}")


if __name__ == "__main__":
    main()
