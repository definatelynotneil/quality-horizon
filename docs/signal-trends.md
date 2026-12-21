**How each month is built.** For every month end, the app takes only the data whose period
had ended by then, then scores it again with the same rules as today (funnel plots, SPC, published
bands). So a month shows what the dashboard would have said at that time. Publication dates are
not known, so a result counts from the end of its period rather than from the day it was published.
That makes recent months slightly optimistic.

**Updated or unchanged.** A result is *updated* in a month if its latest period moved on since the
month before, or if it appeared for the first time. Otherwise it is *unchanged*: the same figure is
carried forward. A signal that stays adverse while unchanged is the same old news. One that stays
adverse after an update has been confirmed by new data.

**New, continuing, resolved.** These compare this month with last month for adverse and watch
signals: *new* means it was not a signal last month, *continuing* means it was, and *resolved*
means it was a signal last month and is not now.

**Filters and their defaults**

| Filter | Default | Choices |
|---|---|---|
| Sidebar (ICB, organisations, service) | as set | same as every tab |
| Service | All with data | any service |
| Domain | All | Safety, Effectiveness, Experience |
| Signals | Adverse and Watch | either or both |
| Split by update | On | off shows plain totals |
| Months | 24 | 12 or 24 |
| Sort services | Most adverse now | Most adverse + watch now; Biggest rise over the last 3 months; Service A–Z |
| Charts per row | 2 | 1, 2 or 3 |

**What a click sets in Indicator charts.** Service = the chart's service. Domain = this tab's
Domain filter. Status = the status of the column clicked (Adverse or Watch); a click on the link
under a chart keeps the default statuses. Everything else returns to its default: Organisation
All (within the sidebar), sort Adverse first then domain, first 25. Indicator charts shows the
latest month, whichever month was clicked.

**Keeping it up to date.** The past months are saved in `data/derived/history/`. Run
`python scripts/build_signal_history.py` after loading new data. If the saved copy does not match
the data or signal settings, the app rebuilds it, which takes about 40 seconds.
