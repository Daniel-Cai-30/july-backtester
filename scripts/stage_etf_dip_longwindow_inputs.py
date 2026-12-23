"""Freeze ONE Yahoo total-return download for the 2005-2025 long-window ETF dip protocol.

    python scripts/stage_etf_dip_longwindow_inputs.py

Writes, under output/frozen_inputs/:
  etf_dip_longwindow_full_2003_2025/       QQQ IWM DIA SPY SHY BIL  (2003-01-01 .. 2025-12-31)  + manifest.json
  etf_dip_longwindow_selection_2003_2014/  the SAME download truncated at 2014-12-31 (so the selection run
                                           cannot see a later price) + manifest.json
Nothing after 2025-12-31 is ever requested. Prices are Yahoo auto_adjust=True (total return: splits AND
distributions reinvested), so an adjusted LEVEL on an early date depends on later distributions; daily
returns (the only thing the rules and metrics use) do not. BIL has no bars before its inception: none are invented.
"""
import datetime as dt
import hashlib
import json
import os
import platform
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

SYMBOLS = ["QQQ", "IWM", "DIA", "SPY", "SHY", "BIL"]
FETCH_START, FULL_END, SELECTION_END = "2003-01-01", "2025-12-31", "2014-12-31"
FULL_DIR = os.path.join(ROOT, "output/frozen_inputs/etf_dip_longwindow_full_2003_2025")
SEL_DIR = os.path.join(ROOT, "output/frozen_inputs/etf_dip_longwindow_selection_2003_2014")


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def write_set(frames, out, window, extra):
    os.makedirs(out, exist_ok=True)
    manifest = {"source": "Yahoo Finance via yfinance, auto_adjust=True (splits + distributions: total return); OHLC all adjusted",
                "yfinance_version": __import__("yfinance").__version__, "pandas_version": pd.__version__,
                "python": platform.python_version(), "downloaded_utc": extra["downloaded_utc"],
                "window": window, "files": {}, **{k: v for k, v in extra.items() if k != "downloaded_utc"}}
    for sym, df in frames.items():
        path = os.path.join(out, f"{sym}.parquet")
        df.to_parquet(path)
        manifest["files"][sym] = {"rows": int(len(df)), "first": str(df.index.min().date()),
                                  "last": str(df.index.max().date()), "sha256": sha256(path)}
    with open(os.path.join(out, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    return manifest


def main():
    from config import CONFIG
    from services import get_data_service
    CONFIG["data_provider"] = "yahoo"
    CONFIG["price_adjustment"] = "total_return"
    fetch = get_data_service()
    frames = {}
    for sym in SYMBOLS:
        df = fetch(sym, FETCH_START, FULL_END, CONFIG)
        if df is None or df.empty:
            raise SystemExit(f"No data for {sym}")
        df = df[df.index <= pd.Timestamp(FULL_END, tz=df.index.tz)] if df.index.tz is not None else df[df.index <= FULL_END]
        frames[sym] = df
        print(f"{sym:4s} {len(df):5d} rows {df.index.min().date()} -> {df.index.max().date()}")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    full = write_set(frames, FULL_DIR, [FETCH_START, FULL_END], {"downloaded_utc": stamp, "purpose": "later evaluation 2015-2025, full-period 2005-2025"})
    cut = {}
    for sym, df in frames.items():
        end = pd.Timestamp(SELECTION_END, tz=df.index.tz) if df.index.tz is not None else pd.Timestamp(SELECTION_END)
        cut[sym] = df[df.index <= end]
    write_set(cut, SEL_DIR, [FETCH_START, SELECTION_END],
              {"downloaded_utc": stamp, "purpose": "selection 2005-2014 (no price after 2014-12-31 present)",
               "derived_from": "etf_dip_longwindow_full_2003_2025 (same download, truncated)",
               "parent_manifest_sha256": sha256(os.path.join(FULL_DIR, "manifest.json"))})
    print("wrote", FULL_DIR, "and", SEL_DIR)


if __name__ == "__main__":
    main()
