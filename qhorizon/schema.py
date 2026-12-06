"""The common shapes every adapter and the signal engine agree on.

Adapters return a tidy *observations* table: one row per organisation,
site, indicator and reporting period. Anything an adapter cannot fill is left
empty; the signal engine works with whatever is present.
"""
from __future__ import annotations

import pandas as pd

OBSERVATION_COLUMNS = {
    "org_code": "string",        # ODS code, must appear in config/organisations.csv
    "site": "string",            # site or unit within the organisation; "" for trust-wide
    "indicator_id": "string",    # must appear in config/indicators.yaml
    "period_start": "datetime64[ns]",
    "period_end": "datetime64[ns]",
    "period_label": "string",    # how the publication names the period
    "value": "float64",          # headline value (proportion 0-1, score, ratio or count)
    "numerator": "float64",      # for count-based methods (funnel, p-chart)
    "denominator": "float64",
    "comparator_value": "float64",   # e.g. England average for the same period
    "comparator_label": "string",
    "published_band": "string",  # a judgement the publisher already made, e.g. CQC band
    "provisional": "bool",
    "source": "string",
    "source_url": "string",
    "note": "string",
    "peer_group": "string",      # peers to compare with nationally (e.g. a staff survey benchmark group)
}

# Signal statuses, worst first. The grid colours a cell by its worst status.
STATUSES = ["adverse", "watch", "ok", "unassessed", "missing", "closed"]
NATIONAL_STATES = ["adverse", "watch", "within", "favourable", "unassessed"]
LOCAL_STATES = ["deteriorating", "improving", "stable", "unassessed"]


def empty_observations() -> pd.DataFrame:
    return conform(pd.DataFrame(columns=list(OBSERVATION_COLUMNS)))


def conform(df: pd.DataFrame) -> pd.DataFrame:
    """Add missing columns and coerce types so tables from any adapter can be concatenated."""
    df = df.copy()
    for col, dtype in OBSERVATION_COLUMNS.items():
        if col not in df:
            df[col] = None
        if dtype.startswith("datetime"):
            df[col] = pd.to_datetime(df[col])
        elif dtype == "bool":
            df[col] = df[col].fillna(False).astype(bool)
        elif dtype == "float64":
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = df[col].fillna("").astype(str)
    return df[list(OBSERVATION_COLUMNS)]
