### How signals are made

Each indicator result gets two independent judgements, then one overall status.

**National position** compares the latest period with other providers or with a published judgement:

| Method | Used for | Rule |
|---|---|---|
| Funnel plot | Proportions with counts for every England provider (A&E 12-hour waits) | Beyond 99.8% limits on the worse side is **adverse**; beyond 95% is **watch**. Limits allow for real between-provider variation (overdispersion, Spiegelhalter 2005), estimated after trimming 10% from each tail. |
| Published band | CQC patient surveys | "Worse" or "much worse than expected" is **adverse**; "somewhat worse" is **watch**. |
| Registry limits | National Joint Registry ratios | Outside control limits on the worse side is **adverse**. |
| Comparator gap | Data gateway measures with only an England average | More than 10% worse than England (relative) is **watch**. This method can never give adverse, because it has no denominators. |

**Local change** compares an organisation with its own history:

| Method | Used for | Rule |
|---|---|---|
| Laney p′ chart | Monthly proportions with counts (large denominators) | Limits from the first 24 months (all months if fewer), adjusted for between-month variation (Laney 2002). |
| XmR chart | Monthly values without counts | The chart Making Data Count uses by default. Moving ranges above 3.267 × the average are screened out before setting limits. |

Both charts apply the four NHS England **Making Data Count** special-cause rules:

1. a single point outside the 3-sigma process limits;
2. a **shift**: 7 or more consecutive points above or below the mean;
3. a **trend**: 7 or more consecutive points all rising or all falling;
4. **two out of three** consecutive points beyond 2 sigma on the same side.

Each flagged point is a *concern* or an *improvement* depending on which direction is better. As with the MDC variation icons, the local state follows the latest point: **deteriorating** if it is part of a concerning special cause, **improving** if part of an improving one, otherwise **stable**. Run lengths are set in `config/settings.yaml`; MDC suggests reacting after 6 points for critical monthly measures. Where an indicator has a `target`, the MDC assurance judgement (consistently passing, consistently failing, or hit and miss) is also shown. MDC recommends at least 15 points for robust limits; series with 12 to 14 points are assessed but marked as such.

**Overall status**

* **Adverse**: national position adverse.
* **Watch**: national watch, or deteriorating locally while still within national limits. This is the early-warning group.
* **OK**: assessed, and neither of the above.
* **Unassessed**: data is loaded but no method can judge it (for example, a count with no benchmark).
* **Missing**: a public measure in the catalogue that this kind of organisation should have, with no data loaded.
* **Closed data** (⊘, hidden by default): the measure exists, but only in a closed dataset such as Model NHS, which is out of scope for the public prototype. Shown in the same plum as other unknowns, but counted separately.
* **Out of date** (◷) is shown alongside the status when the latest period is older than the indicator's staleness rule.

No method adjusts for case mix. ECDS counts are rounded to the nearest 5 by NHS England.

### Adding a dataset

1. Write an adapter in `qhorizon/adapters/` that returns rows in the common observation format (`qhorizon/schema.py`).
2. List it under `adapters` in `config/settings.yaml`.
3. Add its indicators to `config/indicators.yaml`, each linked to a measure in `config/catalogue.csv`.

Nothing in the app needs to change.

## Rates of rare events (funnel_rate)

Infection counts (UKHSA) are compared as rates per 100,000 occupied bed-days, with
bed-days from KH03. Counts are pooled over the last `national_window` months (12 for
infections) before the funnel is drawn, so one bad month in a small trust does not
flag on its own. Limits follow the Poisson model with the same overdispersion handling
as proportions. Peers are restricted to the target's `peer_group` where the source
defines one (e.g. Staff Survey benchmark groups, A&E type 1 vs other).
