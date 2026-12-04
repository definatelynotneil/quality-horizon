"""Aggregate signals into the overview grid and family headline."""
from __future__ import annotations

import pandas as pd

COUNTED = ["adverse", "watch", "ok", "unassessed", "missing", "closed"]


def grid(signals: pd.DataFrame, row: str, domains: list[str], types: list[str]) -> pd.DataFrame:
    """Counts per row x domain x type. ``row`` is a column such as "org", "icb" or "service"."""
    s = signals[signals["domain"].isin(domains) & signals["type"].isin(types)]
    counts = (s.assign(n=1).pivot_table(index=[row, "domain", "type"], columns="status", values="n",
                                         aggfunc="sum", fill_value=0)
              .reindex(columns=COUNTED, fill_value=0))
    stale = s[s["stale"].fillna(False).astype(bool)].groupby([row, "domain", "type"]).size().rename("stale")
    return counts.join(stale).fillna({"stale": 0}).astype(int).reset_index()


def worst(cell: pd.Series) -> str:
    for status in ["adverse", "watch", "ok"]:
        if cell.get(status, 0):
            return status
    if cell.get("unassessed", 0):
        return "unassessed"
    if cell.get("missing", 0):
        return "missing"
    return "closed" if cell.get("closed", 0) else "empty"


def families(signals: pd.DataFrame, catalogue: pd.DataFrame, exclude: list[str]) -> pd.DataFrame:
    """Per organisation and family: flagging, OK, or unknown (nothing assessed)."""
    names = catalogue.assign(name=catalogue["cluster"].str[2:]).drop_duplicates("family").set_index("family")["name"]
    fams = [f for f in sorted(catalogue["family"].unique()) if f not in exclude]
    out = []
    for org, g in signals.groupby("org"):
        for f in fams:
            st = set(g.loc[g["family"] == f, "status"])
            state = ("flagging" if st & {"adverse", "watch"} else "ok" if "ok" in st else "unknown")
            out.append({"org": org, "family": f, "family_name": names.get(f, f), "state": state})
    return pd.DataFrame(out)
