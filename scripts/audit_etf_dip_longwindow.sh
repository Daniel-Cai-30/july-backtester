#!/bin/bash
# usage: scripts/audit_etf_dip_longwindow.sh <run-name-prefix> <hold>   e.g. etf-dip-lw-sel-h5 5
# Runs the accounting/execution/settlement/no-lookahead audits on one run (exit non-zero on any FAIL) and logs them.
cd "$(dirname "$0")/.." && source venv/bin/activate
R=$(ls -d output/runs/${1}_* | head -1)
mkdir -p output/longwindow_2005_2025/audits
python scripts/dip_longwindow_audit.py "$R" --hold $2 > output/longwindow_2005_2025/audits/${1}_audit1.log 2>&1; a=$?
python scripts/dip_longwindow_exit_audit.py "$R" --hold $2 > output/longwindow_2005_2025/audits/${1}_audit2.log 2>&1; b=$?
echo "$1 audit1=$a audit2=$b ($(grep -c PASS output/longwindow_2005_2025/audits/${1}_audit1.log) + $(grep -c PASS output/longwindow_2005_2025/audits/${1}_audit2.log) passes)"
[ $a -eq 0 ] && [ $b -eq 0 ]
