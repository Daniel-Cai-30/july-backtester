#!/bin/bash
# usage: scripts/audit_etf_dip_h7_submission.sh <run-name-prefix> <hold> <threshold> <lookback>
#   e.g. scripts/audit_etf_dip_h7_submission.sh h7sub-sel-later 7 -0.03 3
# Runs the independent strategy/accounting/settlement audits (exit non-zero on any FAIL); logs to output/h7_submission/audits.
cd "$(dirname "$0")/.." && source venv/bin/activate
R=$(ls -d output/runs/${1}_* | head -1)
mkdir -p output/h7_submission/audits
python scripts/dip_longwindow_audit.py "$R" --hold $2 --threshold $3 --lookback $4 > output/h7_submission/audits/${1}_audit1.log 2>&1; a=$?
python scripts/dip_longwindow_exit_audit.py "$R" --hold $2 > output/h7_submission/audits/${1}_audit2.log 2>&1; b=$?
echo "$1 audit1=$a audit2=$b ($(grep -c PASS output/h7_submission/audits/${1}_audit1.log) + $(grep -c PASS output/h7_submission/audits/${1}_audit2.log) passes, $(grep -c FAIL output/h7_submission/audits/${1}_audit1.log)+$(grep -c FAIL output/h7_submission/audits/${1}_audit2.log) FAIL lines)"
[ $a -eq 0 ] && [ $b -eq 0 ]
