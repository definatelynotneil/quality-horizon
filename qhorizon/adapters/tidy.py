"""Load every tidy extract in data/tidy/ (see qhorizon/extract).

Rows for organisations in scope become observations; every row with a
numerator and denominator becomes a peer for funnel plots. Each observation
gets an England comparator for its period: pooled numerator / denominator
across its peer group where counts exist, otherwise the peer-group median.
"""
from __future__ import annotations

import pandas as pd

from qhorizon.adapters import register
from qhorizon.schema import empty_observations


def comparators(df: pd.DataFrame) -> pd.DataFrame:
    keys = ["indicator_id", "period_end", "peer_group"]
    pooled = df.dropna(subset=["numerator", "denominator"]).groupby(keys).agg(
        k=("numerator", "sum"), n=("denominator", "sum")).reset_index()
    pooled["pooled"] = pooled["k"] / pooled["n"]
    med = df.groupby(keys)["value"].median().rename("median").reset_index()
    out = med.merge(pooled[keys + ["pooled"]], on=keys, how="left")
    out["comparator_value"] = out["pooled"].fillna(out["median"])
    out["comparator_label"] = out["pooled"].notna().map({True: "England", False: "Peer median"})
    return out[keys + ["comparator_value", "comparator_label"]]


@register("tidy")
def load(ctx) -> dict:
    folder = ctx.data_dir / "tidy"
    files = sorted(folder.glob("*.csv.gz")) + sorted(folder.glob("*.csv"))
    if not files:
        return {"observations": empty_observations(), "peers": pd.DataFrame()}
    df = pd.concat([pd.read_csv(f, dtype={"org_code": str, "peer_group": str}) for f in files], ignore_index=True)
    df = df[df["indicator_id"].isin(ctx.indicators["id"])]
    df["peer_group"] = df["peer_group"].fillna("")
    for c in ("period_start", "period_end"):
        df[c] = pd.to_datetime(df[c])
    rates = set(ctx.indicators.loc[ctx.indicators["unit"] == "rate", "id"])
    comp = comparators(df)
    # rates are stored per 100,000; the pooled comparator must be too
    comp.loc[comp["indicator_id"].isin(rates) & (comp["comparator_label"] == "England"), "comparator_value"] *= 100000
    obs = df[df["org_code"].isin(ctx.org_codes)].merge(comp, on=["indicator_id", "period_end", "peer_group"], how="left")
    obs = obs.assign(site="", note="", source_url="")
    peers = df.dropna(subset=["numerator", "denominator"])[
        ["indicator_id", "period_end", "org_code", "org_name", "numerator", "denominator", "peer_group"]]
    return {"observations": obs, "peers": peers}
