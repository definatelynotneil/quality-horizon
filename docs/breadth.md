**Question.** When an organisation has several signals, are they one problem seen through several indicators, or several separate problems?

**Two maps, learnt from national data for acute trusts in England.**
- *Moving together over time* (used for **change** signals). For each trust, remove its own usual level and each month's national level, then ask: in months when this trust got worse than usual on one indicator, did it also get worse on the other? A strong link means a shared short-term driver.
- *Poor in the same trusts* (used for **level** signals). Take each trust's average over its latest 12 months and ask: are trusts that are poor on one indicator also poor on the other? A strong link means a shared persistent cause (capacity, culture, case mix, infection control). Quarterly, annual and rolling indicators (SHMI, staff survey, QMCO, occupancy) appear only on this map.

Links are correlations, corrected for sampling noise and shrunk towards zero where the data are thin. Distance on the tree is 1 − r.

**Measures.**
- *Independent signals*: effective number of separate pieces of information, k² / Σr² over the signals' correlations (between 1 and k).
- *Expected by chance*: the same measure for 1,000 random sets of the same size from the indicators the organisation has. "Narrower than chance" means fewer than 10% of random sets were as concentrated.
- *Stories*: signals in the same branch of the tree, cut at the chosen height.
- *% unique*: 1 − R² of a signal given the organisation's other signals on the map.

**Limits.** Most links are weak, so for most sets the independent count is close to the raw count. Correlation is not shared cause. Maps come from acute trusts, so they fit community and mental health trusts less well. Indicators without national monthly data are not on the maps.
