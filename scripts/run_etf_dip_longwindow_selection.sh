#!/bin/bash
# LONG-WINDOW PROTOCOL, step 1: SELECTION RUNS 2005-01-01 .. 2014-12-31 for H = 2,3,5,10,20 on the TRUNCATED frozen inputs
# (no price after 2014-12-31 exists in that folder). Separate continuous $100,000 accounts, gfv_aware, normal costs.
set -e
cd "$(dirname "$0")/.." && source venv/bin/activate
DATA=output/frozen_inputs/etf_dip_longwindow_selection_2003_2014
mkdir -p output/longwindow_2005_2025/logs
run() {
  python main.py --provider parquet --parquet-dir $DATA --start 2005-01-01 --end 2014-12-31 --capital 100000 \
    --portfolio-strategy "ETF Dip long-window hold$1 (SHY/BIL funded)" --set portfolio_settlement=gfv_aware --seed 42 \
    --name "etf-dip-lw-sel-h$1" --no-upload-s3 > "output/longwindow_2005_2025/logs/sel_h$1.log" 2>&1 && echo "done sel h$1" || echo "FAILED sel h$1"
}
for n in 2 3 5 10 20; do run $n & done
wait
