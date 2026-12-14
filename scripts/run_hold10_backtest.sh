#!/bin/bash
# Run the TEN-holding-session time-only strategy ("ETF Dip time-only hold10 (BIL funded)") on frozen total-return data.
# usage: bash scripts/run_hold10_backtest.sh [2023_2025|2015_2022|2008_2015] [stress]
#   DATA=<folder>  override the data folder (must contain QQQ/IWM/DIA/BIL/SPY .parquet files)
# Needs the python environment of README.md to be active. Uploads are disabled. 'stress' = doubled costs (10 bps ETFs, 4 bps BIL).
set -e
cd "$(dirname "$0")/.."
WINDOW=${1:-2023_2025}
case "$WINDOW" in
  2023_2025) D=output/frozen_inputs/etf_dip_yahoo_total_return_2020_2025; S=2023-01-01; E=2025-12-31 ;;
  2015_2022) D=output/frozen_inputs/etf_dip_yahoo_total_return_2015_2022; S=2015-01-01; E=2022-12-31 ;;
  2008_2015) D=output/frozen_inputs/etf_dip_yahoo_total_return;           S=2008-01-01; E=2015-12-31 ;;
  *) echo "unknown window $WINDOW"; exit 1 ;;
esac
DATA=${DATA:-$D}
EXTRA=()
NAME="etf-dip-hold10-$WINDOW"
if [ "$2" = "stress" ]; then EXTRA=(--set 'portfolio_cost_bps={"QQQ":10.0,"IWM":10.0,"DIA":10.0,"BIL":4.0}'); NAME="$NAME-2xcost"; fi
python main.py --provider parquet --parquet-dir "$DATA" --start "$S" --end "$E" --capital 100000 \
  --portfolio-strategy "ETF Dip time-only hold10 (BIL funded)" \
  --set portfolio_settlement=gfv_aware "${EXTRA[@]}" --seed 42 --name "$NAME" --no-upload-s3
echo "Next: python report.py --all output/runs/${NAME}_<timestamp>   (PDF + Markdown tearsheet)"
