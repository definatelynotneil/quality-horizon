"""Merge a new version of the shared indicator catalogue into config/catalogue.csv.

Usage: python scripts/sync_catalogue.py PATH/TO/indicator_catalogue_vX.csv

Columns from the shared file win. The app's own columns (family, expected_for)
are kept for existing ids and derived by rule for new ids.
"""
import sys
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "config" / "catalogue.csv"


def expected_for(r) -> str:
    setting, level = r["setting"], str(r["level"])
    if setting == "System" or level in ("ICB", "Ambulance trust"):
        return ""
    if setting in ("Mental health", "LD and autism"):
        return "mental_health_community"
    if setting in ("Trust-wide", "Community", "Inpatient/community"):
        return "acute|mental_health_community"
    return "acute"


new = pd.read_csv(sys.argv[1], dtype=str).fillna("")
old = pd.read_csv(OUT, dtype=str).fillna("").set_index("id")
new["family"] = new["cluster"].str[0]
new["expected_for"] = [old.loc[i, "expected_for"] if i in old.index else expected_for(r)
                       for i, r in new.iterrows() for i in [r["id"]]]
gone = sorted(set(old.index) - set(new["id"]))
new.to_csv(OUT, index=False)
print(f"{len(new)} measures ({len(set(new['id']) - set(old.index))} new). Removed ids: {gone or 'none'}")
