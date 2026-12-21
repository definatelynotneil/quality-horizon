**How each month is built.** For every month end, the app takes only the data whose period
had ended by then, then scores it again with the same rules as today (funnel plots, SPC, published
bands). So a month shows what the dashboard would have said at that time. Publication dates are
not known, so a result counts from the end of its period rather than from the day it was published.
That makes recent months slightly optimistic.

**Updated or carried over.** A result is *updated* in a month if its latest period moved on since the
month before, or if it appeared for the first time. Otherwise it is *carried over* (hatched): the same figure
is carried forward. A signal that stays adverse while unchanged is the same old news. One that stays
adverse after an update has been confirmed by new data.

**New, continuing, resolved.** These compare this month with last month for adverse and watch
signals: *new* means it was not a signal last month, *continuing* means it was, and *resolved*
means it was a signal last month and is not now.

**What a service is.** A service is one organisation's unit for a service area, for example
UHCW · Orthopaedics or Worcestershire Acute · Emergency care. "Service area" is the kind of
service across organisations (Orthopaedics, Emergency care, Trust-wide, ...).

**Filters and their defaults**

| Filter | Default | Choices |
|---|---|---|
| Sidebar (ICB, organisations, service area) | as set | same as every tab |
| One chart per | Organisation | Organisation or Service |
| Organisation | All | pick one to see each of its services |
| Service area | All | any area with data |
| Domain | All | Safety, Effectiveness, Experience |
| Signals | Adverse and Watch | either or both |
| Hatch carry-overs | On | off shows plain totals |
| Sort | Trust, then most adverse now | Most adverse now; Most adverse + watch now; Biggest rise over the last 3 months; Name A–Z |
| Months | 24 | 12 or 24 |
| Per row | 1 | 1 to 4 |

**Blocks and clicks.** Each block is one indicator signal in that month, stacked adverse first.
Hover a block for the indicator, where it is, the latest reading and whether it had new data or was
carried over (and since when). Clicking a block opens that indicator in the single indicator view.
The link under each chart opens all of that organisation's (or service's) indicators in Indicator
charts, with this tab's Domain filter and everything else at its default.

**Keeping it up to date.** The past months are saved in `data/derived/history/`. Run
`python scripts/build_signal_history.py` after loading new data. If the saved copy does not match
the data or signal settings, the app rebuilds it, which takes about 40 seconds.
