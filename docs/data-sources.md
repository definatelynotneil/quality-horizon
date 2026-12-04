# Public data to collect

The build workspace can't download from NHS or gov.uk sites, so these files need
fetching by hand. Each one covers **every England provider**, which the funnel
plots need. Upload the files as they are; there's no need to filter or tidy them.

Tick each one off as you go. Priority 1 covers the biggest gaps in the grid.

## Priority 1: Safety gaps and replacing hand-collected data

| ✓ | Measure (catalogue id) | Where | Which file(s) |
|---|---|---|---|
| ☐ | SHMI (C01) | [NHS England Digital SHMI, latest](https://digital.nhs.uk/data-and-information/publications/statistical/shmi/2026-11/shmi-data) | The trust-level SHMI data CSV or zip. Older monthly editions give a trend; the last 12 are ideal. |
| ☐ | MRSA, MSSA, E. coli, Klebsiella, P. aeruginosa, C. difficile (E01–E04) | [UKHSA monthly data 2025 to 2026](https://www.gov.uk/government/statistics/mrsa-mssa-gram-negative-bacteraemia-and-cdi-monthly-data-2025-to-2026) | The six ODS files from the August 2026 release (or the latest). |
| ☐ | A&E 4-hour and 12-hour trolley waits (A01, A03) | [NHS England A&E attendances and emergency admissions](https://www.england.nhs.uk/statistics/statistical-work-areas/ae-waiting-times-and-activity/) | The monthly provider-level CSV for each month you can get (24 months is ideal). |
| ☐ | RTT 18 and 52 weeks (B01, B02) | [NHS England RTT waiting times](https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/) | The monthly "Incomplete Provider" XLSX for each month (the full CSV zip is fine too). |
| ☐ | Cancer 28-day FDS, 31-day, 62-day (B03–B05) | [NHS England cancer waiting times](https://www.england.nhs.uk/statistics/statistical-work-areas/cancer-waiting-times/) | The monthly provider-level data (the "CWT CRS" provider extract or the combined monthly CSV). |
| ☐ | Diagnostics over 6 weeks (B06) | [NHS England diagnostic waiting times (DM01)](https://www.england.nhs.uk/statistics/statistical-work-areas/diagnostics-waiting-times-and-activity/) | The monthly provider-level XLSX for each month. |

## Priority 2: workforce and experience

| ✓ | Measure (catalogue id) | Where | Which file(s) |
|---|---|---|---|
| ☐ | NHS Staff Survey (H01–H04) | [NHS Staff Survey results](https://www.nhsstaffsurveys.com/results/) | The national "trust-level" results spreadsheet for the latest year (and the previous year, if available). |
| ☐ | Friends and Family Test (I01) | [NHS England FFT data](https://www.england.nhs.uk/fft/friends-and-family-test-data/) | The monthly A&E and inpatient files for the last 12 months. |
| ☐ | Cancelled operations (B10) | [NHS England cancelled elective operations](https://www.england.nhs.uk/statistics/statistical-work-areas/cancelled-elective-operations/) | The quarterly provider-level file. |
| ☐ | Bed occupancy (A07) | [NHS England bed availability and occupancy](https://www.england.nhs.uk/statistics/statistical-work-areas/bed-availability-and-occupancy/) | The quarterly KH03 provider-level file. |

## Priority 3: worth having

| ✓ | Measure (catalogue id) | Where | Which file(s) |
|---|---|---|---|
| ☐ | CQC ratings (J01, J02) | [CQC: using CQC data](https://www.cqc.org.uk/about-us/transparency/using-cqc-data) | The latest "care directory with ratings" file. |
| ☐ | CQC adult inpatient survey (I02) | CQC surveys pages | The trust-level results file for the latest year. |
| ☐ | Written complaints (I07) | NHS England Digital "Data on written complaints in the NHS" | The latest annual provider-level file. |
| ☐ | Sickness absence (H06) | NHS England Digital "NHS sickness absence rates" | The latest monthly provider-level CSV. |
| ☐ | Never events (D03) | NHS England never events data | The latest provisional or annual list. |

## Already loaded

* ECDS 12-hour waits from arrival (A02): 28 months, July 2024 – October 2026.
* Hand-collected prototype records: NHS England data gateway, CQC surveys, NJR (to be replaced by the Priority 1 files above).
