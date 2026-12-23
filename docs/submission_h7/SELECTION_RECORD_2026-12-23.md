# Selection record: H = 7 sessions, entry threshold -3%, return lookback 3 sessions

**This record was written on 2026-12-23 (UTC 2026-12-23T04:38:37+00:00), AFTER earlier research had already examined 2015-2025.** It is not a
pre-registration. It preserves, and does not replace, the earlier frozen protocol (`docs/research/etf_dip_longwindow_PROTOCOL_2026-12-16.md`,
`output/longwindow_2005_2025/selection/SELECTED_HOLD.json`, which selected H = 3 from {2,3,5,10,20} with the dip rule fixed at -2% / 3 sessions).

## What was selected, and from what data
- Selection window: **2005-01-01 .. 2014-12-31 only** (last session read: 2014-12-31; the inputs were truncated at 2014-12-31 for this record).
- Grid (60 settings): hold H in {3,5,7,10,14} sessions x entry threshold in {-1%,-1.5%,-2%,-3%} x return lookback in {2,3,5} sessions.
- Score: net Sharpe versus the SHY/BIL cash benchmark = sqrt(252) x mean(daily excess) / sample sd (ddof 1); eligible only with at least 10 entries in the window; highest wins.
  Tie rule (never needed): shorter hold, then larger threshold, then shorter lookback.
- Everything else fixed: QQQ/IWM/DIA, 50% single position, 20-session volatility in the dip score (return / (vol x sqrt(lookback))), time-only exit, costs and settlement as in the protocol.
- **Selected: H = 7, threshold = -3% (cumulative return over 3 sessions <= -3%), lookback = 3 sessions** (Sharpe 0.788, 110 entries).

| Rank | H | Threshold | Lookback | Entries | Net CAGR | Excess CAGR (pp) | Sharpe vs cash | Max DD |
|---|---|---|---|---|---|---|---|---|
| 1 | 7 | -3.0% | 3 | 110 | 7.94% | +6.85 | 0.788 | -12.5% |
| 2 | 7 | -1.0% | 3 | 224 | 8.03% | +6.93 | 0.722 | -17.5% |
| 3 | 7 | -1.5% | 3 | 196 | 8.06% | +6.96 | 0.716 | -22.7% |
| 4 | 3 | -2.0% | 3 | 212 | 6.19% | +5.09 | 0.663 | -16.8% |
| 5 | 7 | -2.0% | 3 | 157 | 7.03% | +5.94 | 0.641 | -22.7% |
| 6 | 7 | -1.0% | 2 | 223 | 7.01% | +5.91 | 0.627 | -16.8% |
| 7 | 3 | -1.0% | 3 | 344 | 5.48% | +4.39 | 0.539 | -9.7% |
| 8 | 3 | -1.5% | 3 | 275 | 4.98% | +3.88 | 0.503 | -12.0% |
| 9 | 14 | -2.0% | 3 | 104 | 5.81% | +4.71 | 0.498 | -23.7% |
| 10 | 3 | -2.0% | 5 | 224 | 4.81% | +3.71 | 0.496 | -15.1% |

Full 60-row table: `selection_table_2005_2014.csv`; machine-readable record: `selection_2005_2014.json`.

## Honest disclosures
1. **Earlier exposure.** Before this record existed, the later period (2015-2025) had already been inspected: the frozen-protocol runs of H = 3 (selected) and H = 5, a
   2008-2015 comparison, and a 2023-2025 ten- vs five-session comparison. The 60-setting grid was also run on 2015-2025 in an exploratory session and its results were shown
   to the user before the user asked for the choice to be restricted to 2005-2014. The grid was widened (H = 7 and 14, thresholds, lookbacks) after the H = 3 / H = 5 later-period results were known.
   The selection itself reads no price after 2014-12-31, but 2015-2025 is **not** an untouched or blind holdout and this record is not independent of that exposure.
2. **Simulator, not the engine.** The table comes from the fast stand-alone simulator `scripts/walk_forward_etf_dip.py` (sha256 in the JSON), validated on the full period against the engine
   (identical trade counts 453 / 383 for H = 3 / 5; CAGR within 0.12 pp; no settlement lock). Official figures in the submission come from the engine runs, which were done after this record.
3. **Weak ranking evidence.** Across the 60 settings the 2005-2014 rank correlates only weakly with later ranks (Spearman about 0.10, measured in the exploratory session, not used for any decision here).
   Selection among 60 settings on about 110-340 entries each is noisy; H = 7 settings performed well as a group, which is the stronger argument than the single top cell.
4. **Re-derivation.** The earlier selection table was computed in an interactive session and not saved; this file re-derives it (same code, same data, truncated at 2014-12-31) and reproduces the same top setting.
