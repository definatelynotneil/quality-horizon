# Data-derived indicator distance: first experiment (11 Dec 2026)

Script: `analysis/indicator_distance.py` (uses `qhorizon/distance.py`). Outputs in `analysis/out/`.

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
