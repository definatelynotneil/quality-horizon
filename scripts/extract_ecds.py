"""Rebuild data/raw/ecds_12hr/ecds_12hr_providers.csv from NHS England workbooks.

Usage:
    python scripts/extract_ecds.py PATH/TO/WORKBOOKS [--index sources.csv]

Workbooks must be named YYYY-MM-<original name>.xlsx. ``--index`` is an
optional CSV with ``date`` and ``url`` columns giving each workbook's source.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qhorizon.adapters.ecds_12hr import extract_workbooks  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "raw" / "ecds_12hr" / "ecds_12hr_providers.csv"

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--index", type=Path, default=None)
    a = p.parse_args()
    df = extract_workbooks(a.folder, a.index)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"{len(df)} provider-months, {df['month'].nunique()} months, {df['org_code'].nunique()} providers -> {OUT}")
