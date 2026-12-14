"""Freeze one Yahoo total-return download for the ETF dip baseline (QQQ, IWM, DIA, BIL, SPY).

Why: Yahoo's adjusted prices differ by ~1e-6 between fetches (and when only the request
start changes), so a live Yahoo run is not reproducible to the cent. This writes ONE
download to per-symbol parquet files plus a manifest with SHA-256 hashes, and the
baseline is then run with ``--provider parquet`` against those files.

    python scripts/stage_etf_dip_inputs.py            # -> output/frozen_inputs/etf_dip_yahoo_total_return/

The window covers the development period (2008-01-01 .. 2015-12-31) plus the engine's
400-calendar-day indicator warm-up. Nothing after 2015-12-31 is downloaded.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SYMBOLS = ["QQQ", "IWM", "DIA", "BIL", "SPY"]
DEV_START, DEV_END, WARMUP_DAYS = "2008-01-01", "2015-12-31", 400
LAST_ALLOWED_END = "2025-12-31"      # development (to 2015), validation (2016-2019) and the final test (2020-2025). Nothing in 2026 is ever downloaded.
DEFAULT_OUT = os.path.join("output", "frozen_inputs", "etf_dip_yahoo_total_return")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--end", default=DEV_END, help="last date to download (default: end of the development period)")
    ap.add_argument("--start", default=DEV_START, help="first EVALUATED date; warm-up is fetched before it")
    args = ap.parse_args()
    if pd.Timestamp(args.end) > pd.Timestamp(LAST_ALLOWED_END):
        raise SystemExit(f"Refusing to download after {LAST_ALLOWED_END} (2026 prices are not to be touched)")

    from config import CONFIG
    from services import get_data_service
    CONFIG["data_provider"] = "yahoo"
    CONFIG["price_adjustment"] = "total_return"        # yfinance auto_adjust=True: splits + dividends
    fetch = get_data_service()
    start = (pd.Timestamp(args.start) - pd.Timedelta(days=WARMUP_DAYS)).strftime("%Y-%m-%d")
    os.makedirs(args.out, exist_ok=True)
    manifest = {"source": "Yahoo Finance via yfinance, auto_adjust=True (total return)",
                "downloaded_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                "evaluation_start": args.start, "window": [start, args.end], "files": {}}
    for sym in SYMBOLS:
        df = fetch(sym, start, args.end, CONFIG)
        if df is None or df.empty:
            raise SystemExit(f"No data returned for {sym}")
        path = os.path.join(args.out, f"{sym}.parquet")
        df.to_parquet(path)
        with open(path, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        manifest["files"][sym] = {"rows": int(len(df)), "first": str(df.index.min().date()),
                                  "last": str(df.index.max().date()), "sha256": digest}
        print(f"{sym:4s} {len(df):5d} rows  {df.index.min().date()} -> {df.index.max().date()}")
    with open(os.path.join(args.out, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(f"Wrote {len(SYMBOLS)} files + manifest.json to {args.out}")


if __name__ == "__main__":
    main()
