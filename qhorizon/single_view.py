"""Picking what the single indicator view shows.

A view is keyed by (indicator, organisation, site). Inequalities later: add a fourth key,
``breakdown`` (e.g. deprivation quintile or ethnic group), once observations carry a breakdown
column; every function here takes the rows to choose from, so a breakdown filter can be applied
to ``rows`` first without changing them.
"""
from __future__ import annotations

import pandas as pd

RANK = {k: i for i, k in enumerate(["adverse", "watch", "unassessed", "ok", "context"])}
ICON = {"adverse": "▲", "watch": "●", "ok": "✓", "unassessed": "?", "context": "·"}


def search(rows: pd.DataFrame, q: str) -> pd.DataFrame:
    q = (q or "").strip().lower()
    if not q:
        return rows
    hay = (rows["name"].fillna("") + " " + rows["org"].fillna("") + " " + rows["site"].fillna("") + " "
           + rows["service"].fillna("") + " " + rows["domain"].fillna("")).str.lower()
    return rows[hay.str.contains(q, regex=False)]


def indicator_options(rows: pd.DataFrame) -> list[str]:
    """Indicator ids, worst status first, then name."""
    g = rows.assign(_o=rows["status"].map(RANK)).groupby("indicator_id").agg(o=("_o", "min"), name=("name", "first"))
    return g.sort_values(["o", "name"]).index.tolist()


def indicator_labels(rows: pd.DataFrame) -> dict[str, str]:
    """Readable, unique labels: the name, plus the period where two indicators share a name."""
    first = rows.drop_duplicates("indicator_id").set_index("indicator_id")
    dup = first["name"].duplicated(keep=False)
    return {i: (f"{r['name']} ({r['period_label']})" if dup[i] else r["name"]) for i, r in first.iterrows()}


def places(rows: pd.DataFrame, indicator_id: str) -> pd.DataFrame:
    """Every organisation and site with this indicator, worst first."""
    p = rows[rows["indicator_id"] == indicator_id]
    return p.assign(_o=p["status"].map(RANK)).sort_values(["_o", "org", "site"])


def same_service(rows: pd.DataFrame, x) -> pd.DataFrame:
    """Other indicators for the same service (organisation · service area), worst first."""
    p = rows[(rows["org_code"] == x["org_code"]) & (rows["service"] == x["service"]) &
             ~((rows["indicator_id"] == x["indicator_id"]) & (rows["site"] == x["site"]))]
    return p.assign(_o=p["status"].map(RANK)).sort_values(["_o", "name", "site"])


def place_label(r) -> str:
    return f"{ICON.get(r['status'], '')} {r['org']}" + (f" · {r['site']}" if r["site"] else "")


def indicator_label(r, labels: dict) -> str:
    return f"{ICON.get(r['status'], '')} {labels.get(r['indicator_id'], r['name'])}" + \
        (f" · {r['site']}" if r["site"] else "")
