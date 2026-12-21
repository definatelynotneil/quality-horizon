"""Data dictionary: one table joining the indicator catalogue (what we would like to know)
with the indicators actually loaded (how each is measured and judged), plus coverage counts."""
from __future__ import annotations

import pandas as pd

NATIONAL = {"funnel_proportion": "Funnel plot (proportion) against England", "funnel_rate": "Funnel plot (rate) against England",
            "published_band": "Published judgement band", "registry_limits": "Registry control limits",
            "comparator_gap": "Gap to published comparator", "none": "None"}
LOCAL = {"laney_p": "Laney p′ SPC chart", "xmr": "XmR SPC chart", "none": "None"}
POLARITY = {"lower_is_better": "Lower is better", "higher_is_better": "Higher is better", "neutral": "No direction"}

COLUMNS = ["Catalogue ID", "Measure", "Indicator loaded", "Family", "Domain", "Donabedian type", "Service / setting",
           "Phase", "Data status", "Organisations with data", "Unit", "Direction", "National test", "Local test (SPC)",
           "Frequency", "Out of date after (days)", "Source", "Access", "Available to team", "Description"]


def build(catalogue: pd.DataFrame, indicators: pd.DataFrame, signals: pd.DataFrame) -> pd.DataFrame:
    """One row per loaded indicator, plus one row per catalogue measure with no indicator loaded."""
    has_data = signals[~signals["status"].isin(["missing", "closed"])]
    orgs_by_ind = has_data.groupby("indicator_id")["org"].nunique()
    cat = catalogue.set_index("id")
    rows = []
    for _, ind in indicators.iterrows():
        c = cat.loc[ind["catalogue_id"]] if ind["catalogue_id"] in cat.index else pd.Series(dtype=object)
        n = int(orgs_by_ind.get(ind["id"], 0))
        rows.append({
            "Catalogue ID": ind["catalogue_id"], "Measure": c.get("indicator", ""), "Indicator loaded": ind["name"],
            "Family": c.get("cluster", ""), "Domain": ind["domain"], "Donabedian type": ind["type"],
            "Service / setting": ind["service"], "Phase": c.get("phase", ""),
            "Data status": "Loaded" if n else "Defined, no rows for these organisations",
            "Organisations with data": n, "Unit": ind["unit"], "Direction": POLARITY.get(ind["polarity"], ind["polarity"]),
            "National test": NATIONAL.get(ind["national_method"], ind["national_method"]),
            "Local test (SPC)": LOCAL.get(ind["local_method"], ind["local_method"]),
            "Frequency": ind["frequency"], "Out of date after (days)": ind["stale_after_days"],
            "Source": ind["source"], "Access": c.get("access", ""), "Available to team": c.get("available_to_team", ""),
            "Description": ind.get("description", "") or "",
        })
    loaded = set(indicators["catalogue_id"])
    for cid, c in cat.iterrows():
        if cid in loaded:
            continue
        rows.append({
            "Catalogue ID": cid, "Measure": c["indicator"], "Indicator loaded": "", "Family": c["cluster"],
            "Domain": c["domain"], "Donabedian type": c["donabedian"], "Service / setting": c["setting"],
            "Phase": c.get("phase", ""), "Data status": "Not loaded", "Organisations with data": 0, "Unit": "",
            "Direction": (c.get("direction") or "").capitalize(), "National test": "", "Local test (SPC)": "",
            "Frequency": c["frequency"], "Out of date after (days)": None, "Source": c["source"],
            "Access": c["access"], "Available to team": c.get("available_to_team", ""),
            "Description": f"Planned method: {c['signal_method']}" if c.get("signal_method") else "",
        })
    return pd.DataFrame(rows, columns=COLUMNS).sort_values(["Catalogue ID", "Indicator loaded"], kind="stable")
