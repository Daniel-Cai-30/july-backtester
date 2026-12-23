#!/bin/bash
# Official engine runs for the H7 / -3% / 3 revision and its fixed five-session baseline.
# Fresh continuous $100,000 accounts (all in the cash sleeve at the first open), gfv_aware settlement, normal costs, seed 42.
#   later period 2015-01-01..2025-12-31 and full period 2005-01-01..2025-12-31, for both versions (4 runs).
set -e
cd "$(dirname "$0")/.." && source venv/bin/activate
DATA=output/frozen_inputs/etf_dip_longwindow_full_2003_2025
LOG=output/h7_submission/logs; mkdir -p "$LOG"
run() {  # tag start strategy-name
  python main.py --provider parquet --parquet-dir $DATA --start $2 --end 2025-12-31 --capital 100000 \
    --portfolio-strategy "$3" --set portfolio_settlement=gfv_aware --seed 42 \
    --name "$1" --no-upload-s3 > "$LOG/$1.log" 2>&1 && echo "done $1" || echo "FAILED $1"
}
SEL="ETF Dip selected H7 thr3 lb3 (SHY/BIL funded)"; BASE="ETF Dip long-window hold5 (SHY/BIL funded)"
run h7sub-sel-later 2015-01-01 "$SEL" &
run h7sub-sel-full  2005-01-01 "$SEL" &
run h7sub-base-later 2015-01-01 "$BASE" &
run h7sub-base-full  2005-01-01 "$BASE" &
wait
