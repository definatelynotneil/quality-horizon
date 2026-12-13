# Data-derived indicator distance (experiments, Dec 2026)

Script: `analysis/indicator_distance.py` (uses `qhorizon/distance.py`). Outputs in `analysis/out/`. Round 2 (13 Dec) is at the end and supersedes round 1's figures and CSVs.

## Round 1 (11 Dec)

## Question
When a trust has several adverse signals, how much unique information do they carry?
Tightly grouped signals suggest a narrow problem; spread-out ones suggest something wider.

## Method
- 16 monthly public indicators (A&E 4h and 12h DTA, cancer FDS/31d/62d, DM01, RTT 18wk/52wk,
  six HCAI organisms, FFT A&E and inpatient) for 121 acute trusts in England, Apr 2022 to Oct 2026
  (most pairs overlap for far less: DM01, RTT and FFT only have 13 months).
- Values turned so that higher always means worse.
- **Temporal view** (moving together over time): remove each trust's own level and each month's
  national level, then pool the leftover movements across all trust-months.
- **Cross-sectional view** (going wrong in the same trusts): each trust's average position over
  Oct 2025 to Sep 2026, rank correlation across trusts.
- Correlations corrected for sampling noise (where an indicator is reliable enough) and shrunk
  towards 0 according to how much data each pair shares.
- **Breadth** of a set of k signals = effective number of independent signals
  (participation ratio k² / Σr², between 1 and k), compared with 1,000 random sets of k drawn from
  the indicators that trust actually has. Mean 1 − r is reported alongside.
- Adverse signal = SPC concern at the latest point (app's Laney p′ / XmR, MDC rules). The rule is a
  named, swappable function (`signal_rules`).

## Findings
1. **Over time, these indicators mostly move independently.** Effective number is 14.3 of 16. Only
   three groups move together: RTT 18wk with 52wk (r 0.59), cancer 62d with FDS and 31d (about 0.4),
   and a weak urgent care and experience group (A&E 4h, FFT A&E, around 0.1 to 0.2). Averaging over
   3 or 6 months hardly changes this (14.1, 13.9).
2. **Across trusts there is more structure** (effective number 9.3): an HCAI block, an elective and
   cancer block (RTT, DM01, cancer), and A&E with CDI.
3. **HCAI at monthly trust level is almost all sampling noise** (reliability about 0.05 to 0.08), so
   it cannot be placed in the temporal view. Its correlations sit near 0, which means "can't tell",
   not "independent".
4. **A shared-denominator artefact was caught and removed.** HCAI rates all use the same bed-days, so
   they appeared strongly correlated (r about 0.6). Counts are not correlated at all. Rates are now
   recomputed using a fixed denominator per trust.
5. **Breadth in practice.** 55 of 121 trusts have 2 or more current SPC concerns. In the temporal view
   breadth is close to the signal count for nearly all of them. The clearest narrow cases are
   RR7 (three cancer measures, effective 2.4 of 3) and RXP (six elective, cancer and A&E signals,
   effective 4.8 against 5.8 expected by chance). Worcestershire Acute (12h DTA, cancer 31d, DM01) is
   broad: 3.0 of 3. South Warwickshire (DM01, RTT 52wk) is 2.0 of 2.

## Caveats
- With 16 indicators from 6 sources the measure mostly re-discovers "same dataset". It needs indicators
  from more varied sources (SHMI, staff survey, workforce, maternity) to say anything new. Those are
  quarterly or annual, so they fit only the cross-sectional view.
- Temporal correlation after removing month effects ignores shocks shared nationally. That suits
  "what is unique to this trust" but misses joint effects of things like winter.
- Shrinkage strength and the 1/3 effective-sample factor are judgement calls, not tuned values.

## Round 2 (13 Dec): level signals, wider indicators, co-occurrence

**Changes**
- 8 slower indicators added, in the cross-sectional view only: SHMI, QMCO 28-day, KH03 G&A occupancy, and
  five NHS Staff Survey items (2025). That makes 24 indicators. SHMI uses its latest rolling 12 months;
  the others use each indicator's latest 12 months.
- **Level signals**: national position over the same window (funnel with overdispersion; a robust z-score
  for engagement and occupancy, which have no sampling model). Rules: `level_adverse` and
  `level_watch_plus` (watch or adverse). SPC signals are matched to the temporal map and level signals to
  the cross-sectional map.
- **Co-occurrence maps**: phi between binary flags. `cooc_spc` uses SPC concern points across trust-months;
  `cooc_level` uses watch-or-adverse flags across trusts.
- **Per-signal uniqueness**: 1 − R² of each signal given the others in the set, shown in brackets.

**Findings**
| Map | Effective number | Agrees with temporal | Agrees with cross-sectional |
|---|---|---|---|
| Temporal (16) | 14.4 | – | 0.53 |
| Cross-sectional (24) | 10.9 | 0.53 | – |
| SPC co-occurrence (16) | 15.5 | 0.74 | 0.42 |
| Level co-occurrence (24) | 15.9 | 0.46 | 0.63 |

- The cross-sectional tree gives five readable groups: **staff culture** (all five survey items, with 12h
  DTA and FFT A&E attached); **elective access** (RTT, cancer, DM01, QMCO); **Gram-negative and staph
  bacteraemia**; **A&E 4h with CDI and SHMI**; **occupancy with FFT inpatient**.
- The HCAI block is probably not a denominator artefact: CDI shares the same bed-days but does not join it.
  Case mix (specialist and tertiary work) is a more likely shared cause. This is a guess.
- **Co-occurrence agrees with the continuous maps but is much weaker** (close to independent). Turning values
  into flags throws information away, and flags are rare (35 trusts have any adverse level flag). It works
  as a cross-check, and it measures what we actually act on, but with 121 trusts it is too noisy to be the
  main map. Some of its cross-domain pairs (A&E 4h with CDI, FFT inpatient with staff recommend-care) are
  interesting but not established.
- Breadth now points at factors. Example: RAJ has 11 watch-or-adverse level signals but only 4.8 effective
  (7.4 expected by chance). The five staff-survey items score 0.16 to 0.28 uniqueness (one story), cancer
  and RTT about 0.3 to 0.5 (a second), and FFT inpatient 0.90 (on its own).
- Local: Worcestershire Acute level watch-or-adverse on 12h DTA (1.00), cancer 31d and 62d (0.65 each), so
  2.4 effective: two stories. George Eliot: QMCO adverse only. Others have no level flags.

**Caveats added**
- Robust z-scores for engagement and occupancy are a stand-in for a proper sampling model.
- The staff survey is one annual snapshot, so its block can only appear in the cross-sectional view.
- Phi for rare flags is unstable. Odds ratios or tetrachoric correlation would be alternatives if
  co-occurrence becomes a main view.
