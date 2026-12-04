"""NHS England ECDS 12-hour waits in A&E (Type 1 and 2), by provider and month.

Two publication formats are handled:

* "Supplementary ECDS Analysis" workbooks (to September 2025), sheet
  "System & Provider Summary - T1".
* "ECDS Performance" workbooks (from October 2025), sheet "12 Hour Performance",
  where each provider has a "Total" row followed by its sites.

``extract_workbooks`` turns a folder of workbooks into one tidy CSV that is
committed to the repo, so the app never has to open spreadsheets at runtime.
``load`` reads that CSV and returns observations for the organisations in
scope plus an England-wide peer table for funnel plots.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from qhorizon.adapters import register
from qhorizon.schema import empty_observations

INDICATOR_ID = "ae_12hr_wait"
SOURCE = "NHS England ECDS 12-hour performance"
SUPPRESSED = {"*", "**", "-", "", None}


def _num(v):
    if v in SUPPRESSED or (isinstance(v, str) and v.strip() in SUPPRESSED):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _rows(path: Path, sheet: str):
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet]
    for row in ws.iter_rows(values_only=True):
        yield [c.strip() if isinstance(c, str) else c for c in row]
    wb.close()


def _parse_old(path: Path):
    header = None
    for r in _rows(path, "System & Provider Summary - T1"):
        if header is None:
            if "Org Code" in r:
                header = {name: i for i, name in enumerate(r) if isinstance(name, str)}
            continue
        code = r[header["Org Code"]]
        region = r[header["Region"]]
        if not code or code == "-" or region in (None, "-"):
            continue
        if str(code).startswith("Q"):  # ICB rows
            continue
        denom_col = next(c for c in header if c.startswith("A&E Attendances") and "Denominator" in c)
        k_col = next(c for c in header if ">12hrs" in c)
        yield {
            "org_code": code,
            "org_name": r[header["Org Name"]],
            "n": _num(r[header[denom_col]]),
            "k": _num(r[header[k_col]]),
        }


def _parse_new(path: Path):
    header_seen = False
    for r in _rows(path, "12 Hour Performance"):
        if not header_seen:
            header_seen = "Organisation Code" in r
            continue
        # columns: _, parent, organisation, code, T1&2 total, T1&2 over 12h, %, all-type...
        if len(r) < 6 or r[2] != "Total":
            continue
        yield {"org_code": r[3], "org_name": r[1], "n": _num(r[4]), "k": _num(r[5])}


def extract_workbooks(folder: Path, index_csv: Path | None = None) -> pd.DataFrame:
    """Parse every workbook named ``YYYY-MM-*.xlsx`` in ``folder``."""
    urls = {}
    if index_csv and Path(index_csv).exists():
        idx = pd.read_csv(index_csv, dtype=str)
        urls = dict(zip(idx["date"], idx["url"]))
    out = []
    for path in sorted(Path(folder).glob("*.xlsx")):
        m = re.match(r"(\d{4}-\d{2})-", path.name)
        if not m:
            continue
        month = m.group(1)
        parser = _parse_new if "ECDS_Performance" in path.name else _parse_old
        for rec in parser(path):
            if rec["n"] is None or rec["n"] <= 0:
                continue
            rec.update(
                month=month,
                provisional="Provisional" in path.name,
                source_url=urls.get(month, ""),
            )
            out.append(rec)
    df = pd.DataFrame(out, columns=["month", "org_code", "org_name", "n", "k", "provisional", "source_url"])
    return df.sort_values(["month", "org_code"]).reset_index(drop=True)


@register("ecds_12hr")
def load(ctx) -> dict:
    """Return local observations and an England provider peer table."""
    path = ctx.data_dir / "raw" / "ecds_12hr" / "ecds_12hr_providers.csv"
    if not path.exists():
        return {"observations": empty_observations(), "peers": pd.DataFrame()}
    df = pd.read_csv(path, dtype={"month": str, "org_code": str})
    df = df.dropna(subset=["n", "k"])
    period = pd.PeriodIndex(df["month"], freq="M")
    df["period_start"] = period.start_time
    df["period_end"] = period.end_time.normalize()

    peers = df.assign(indicator_id=INDICATOR_ID)[
        ["indicator_id", "period_end", "org_code", "org_name", "k", "n"]
    ].rename(columns={"k": "numerator", "n": "denominator"})

    local = df[df["org_code"].isin(ctx.org_codes)]
    obs = pd.DataFrame(
        {
            "org_code": local["org_code"],
            "site": "",
            "indicator_id": INDICATOR_ID,
            "period_start": local["period_start"],
            "period_end": local["period_end"],
            "period_label": pd.PeriodIndex(local["month"], freq="M").strftime("%b %Y"),
            "value": local["k"] / local["n"],
            "numerator": local["k"],
            "denominator": local["n"],
            "comparator_value": None,
            "comparator_label": "",
            "published_band": "",
            "provisional": local["provisional"].astype(bool),
            "source": SOURCE,
            "source_url": local["source_url"].fillna(""),
            "note": "",
        }
    )
    return {"observations": obs, "peers": peers}
