#!/bin/bash
# LONG-WINDOW PROTOCOL, step 2 (only after scripts/select_etf_dip_hold.py wrote SELECTED_HOLD.json):
#   later evaluation 2015-01-01 .. 2025-12-31 and full period 2005-01-01 .. 2025-12-31, for the SELECTED hold and fixed 5.
# Fresh continuous $100,000 accounts (all in the cash sleeve at the first open, no carried position), gfv_aware, normal costs.
set -e
cd "$(dirname "$0")/.." && source venv/bin/activate
SEL=output/longwindow_2005_2025/selection/SELECTED_HOLD.json
[ -f "$SEL" ] || { echo "no $SEL: run the selection first"; exit 1; }
H=$(python -c "import json;print(json.load(open('$SEL'))['selected_hold_sessions'])")
DATA=output/frozen_inputs/etf_dip_longwindow_full_2003_2025
mkdir -p output/longwindow_2005_2025/logs
HOLDS="$H"; [ "$H" != "5" ] && HOLDS="$H 5"
run() {  # kind start hold
  python main.py --provider parquet --parquet-dir $DATA --start $2 --end 2025-12-31 --capital 100000 \
    --portfolio-strategy "ETF Dip long-window hold$3 (SHY/BIL funded)" --set portfolio_settlement=gfv_aware --seed 42 \
    --name "etf-dip-lw-$1-h$3" --no-upload-s3 > "output/longwindow_2005_2025/logs/$1_h$3.log" 2>&1 && echo "done $1 h$3" || echo "FAILED $1 h$3"
}
for h in $HOLDS; do run eval 2015-01-01 $h & run full 2005-01-01 $h & done
wait
