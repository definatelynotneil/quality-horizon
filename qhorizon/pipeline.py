"""Run every configured adapter, score the results and summarise them."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from qhorizon import adapters, config
from qhorizon.schema import conform
from qhorizon.signals import engine


NOT_PROVIDERS = {"TOTAL", "ENGLAND", "ENG"}
UNIT_SEP = " · "


def add_unit(df: pd.DataFrame) -> pd.DataFrame:
    """A service is one organisation's unit for a service area, e.g. "UHCW · Orthopaedics".
    The ``service`` column is the area; ``service_unit`` is the service as people mean it."""
    return df.assign(service_unit=df["org"].astype(str) + UNIT_SEP + df["service"].fillna("").astype(str))


@dataclass
class Results:
    ctx: config.Context
    observations: pd.DataFrame
    peers: pd.DataFrame
    signals: pd.DataFrame
    warnings: list[str]


def run(ctx: config.Context | None = None) -> Results:
    ctx = ctx or config.load()
    obs, peers, warnings = [], [], []
    for name in ctx.settings["adapters"]:
        out = adapters.get(name)(ctx)
        o = conform(out["observations"])
        unknown = set(o["indicator_id"]) - set(ctx.indicators["id"])
        if unknown:
            warnings.append(f"{name}: dropped indicators not in catalogue: {sorted(unknown)[:5]}")
            o = o[~o["indicator_id"].isin(unknown)]
        obs.append(o)
        if out.get("peers") is not None and len(out["peers"]):
            peers.append(out["peers"])
    observations = pd.concat(obs, ignore_index=True)
    peers_df = pd.concat(peers, ignore_index=True) if peers else pd.DataFrame(
        columns=["indicator_id", "period_end", "org_code", "org_name", "numerator", "denominator"])
    peers_df["period_end"] = pd.to_datetime(peers_df["period_end"])
    # National totals (e.g. the "TOTAL" row in the A&E monthly CSV) are not providers: keeping
    # them in the funnel pool double-counts England and inflates both the mean and overdispersion.
    peers_df = peers_df[~peers_df["org_code"].astype(str).str.strip().str.upper().isin(NOT_PROVIDERS)]
    signals = add_unit(engine.score(ctx, observations, peers_df))
    return Results(ctx, observations, peers_df, signals, warnings)
