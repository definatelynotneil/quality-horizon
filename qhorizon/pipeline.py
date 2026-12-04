"""Run every configured adapter, score the results and summarise them."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from qhorizon import adapters, config
from qhorizon.schema import conform
from qhorizon.signals import engine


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
    signals = engine.score(ctx, observations, peers_df)
    return Results(ctx, observations, peers_df, signals, warnings)
