"""Extractors: turn published files (as downloaded) into tidy CSVs.

Each extractor reads every relevant file in a folder of raw downloads and
returns one tidy table covering **all England providers**, with the columns
in ``TIDY_COLUMNS``. ``scripts/extract_all.py`` writes each table to
``data/tidy/<name>.csv.gz``; the ``tidy`` adapter loads them all.

Keeping every provider (not just the ones in scope) is what lets the app draw
funnel plots and compute England comparators.
"""
from __future__ import annotations

import re
import warnings

import pandas as pd

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

TIDY_COLUMNS = [
    "indicator_id", "org_code", "org_name", "period_start", "period_end", "period_label",
    "value", "numerator", "denominator", "published_band", "provisional", "peer_group",
    "source", "source_file",
]

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], start=1)}


def month_from_text(text: str) -> pd.Period:
    """Find 'March 2026', 'MARCH-2026', 'mar-26', 'Sept 2026' and similar in text."""
    t = text.lower().replace("_", " ").replace("-", " ")
    m = re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{4}|\d{2})\b", t)
    if not m:
        raise ValueError(f"No month found in {text!r}")
    mon = next(v for k, v in MONTHS.items() if k.startswith(m.group(1)))
    yr = int(m.group(2))
    yr += 2000 if yr < 100 else 0
    return pd.Period(year=yr, month=mon, freq="M")


def find_header(df: pd.DataFrame, label: str) -> int:
    for i, row in df.iterrows():
        if any(str(c).strip() == label for c in row):
            return i
    raise ValueError(f"Header containing {label!r} not found")


def with_header(df: pd.DataFrame, label: str) -> pd.DataFrame:
    """Use the first row containing ``label`` as the header and drop rows above it."""
    i = find_header(df, label)
    out = df.iloc[i + 1:].copy()
    out.columns = [str(c).strip() for c in df.iloc[i]]
    return out


def title_period(df: pd.DataFrame) -> str:
    """The value next to 'Period:' in an NHS England title block."""
    for _, row in df.head(15).iterrows():
        vals = [str(v) for v in row if str(v) != "nan"]
        if vals and vals[0].strip().startswith("Period"):
            return " ".join(vals[1:]) if len(vals) > 1 else vals[0].split(":", 1)[1]
    raise ValueError("No Period: row")


def tidy(rows: list[dict] | pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    for c in TIDY_COLUMNS:
        if c not in df:
            df[c] = None
    df["provisional"] = df["provisional"].fillna(False).astype(bool)
    df["peer_group"] = df["peer_group"].fillna("")
    df["published_band"] = df["published_band"].fillna("")
    return df[TIDY_COLUMNS]


def monthly(period: pd.Period) -> dict:
    return {"period_start": period.start_time.normalize(), "period_end": period.end_time.normalize(),
            "period_label": period.strftime("%b %Y")}
