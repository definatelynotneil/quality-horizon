"""Turn observations into one signal row per organisation, site and indicator,
plus a "missing" row for each catalogue measure an organisation should have
but doesn't."""
from __future__ import annotations

import pandas as pd

from qhorizon.signals import methods

COMBINE_NOTE = (
    "Adverse: national position adverse. Watch: national watch, or local deterioration "
    "while nationally within limits (early warning). OK: assessed and neither of those. "
    "Unassessed: data present but no method could judge it."
)


def combine(national: str, local: str) -> str:
    if national == "adverse":
        return "adverse"
    if national == "watch" or local == "deteriorating":
        return "watch"
    if national in ("within", "favourable") or local in ("stable", "improving"):
        return "ok"
    return "unassessed"


def peer_pool(ind, latest, peers, series=None):
    """Peers for the national comparison: same indicator and peer group, pooled over the
    last ``national_window`` periods. Returns (pool, target numerator, target denominator)."""
    p = peers[peers["indicator_id"] == ind["id"]]
    group = latest.get("peer_group", "") if hasattr(latest, "get") else ""
    if group and "peer_group" in p and (p["peer_group"] == group).any():
        p = p[p["peer_group"] == group]
    window = int(ind.get("national_window") or 1)
    periods = sorted(p.loc[p["period_end"] <= latest["period_end"], "period_end"].unique())[-window:]
    p = p[p["period_end"].isin(periods)]
    if window > 1:
        p = p.groupby("org_code", as_index=False).agg(
            numerator=("numerator", "sum"), denominator=("denominator", "sum"), org_name=("org_name", "first"),
            n_periods=("period_end", "nunique"))
        p = p[p["n_periods"] == len(periods)]
        if series is not None:
            s = series[series["period_end"].isin(periods)]
            return p, s["numerator"].sum(), s["denominator"].sum()
    return p, latest["numerator"], latest["denominator"]


def _national(ind, latest, peers, settings, series=None) -> dict:
    sig = settings["signals"]
    method = ind["national_method"]
    if method in ("funnel_proportion", "funnel_rate"):
        pool, k, n = peer_pool(ind, latest, peers, series)
        fn = methods.funnel_proportion if method == "funnel_proportion" else methods.funnel_rate
        return fn(pool, k, n, ind["polarity"], outer_z=sig["funnel_outer_z"], inner_z=sig["funnel_inner_z"],
                  overdispersion=sig["overdispersion"], winsorise=sig["winsorise"])
    if method == "published_band":
        return methods.published_band(latest["published_band"], settings.get("published_bands", {}))
    if method == "registry_limits":
        return methods.registry_limits(latest["published_band"], latest["value"], ind["polarity"])
    if method == "comparator_gap":
        tol = ind["gap_tolerance"] if ind["gap_tolerance"] is not None else sig["default_gap_tolerance"]
        return methods.comparator_gap(latest["value"], latest["comparator_value"], ind["polarity"], tol)
    return {"state": "unassessed"}


def _local(ind, series, settings) -> dict:
    sig = settings["signals"]
    method = ind["local_method"]
    if method == "laney_p":
        s = series.dropna(subset=["numerator", "denominator"])
        return methods.laney_p(s["numerator"], s["denominator"], ind["polarity"],
                               baseline_points=sig["spc_baseline_points"], min_points=sig["spc_min_points"],
                               shift_run=sig["spc_shift_run"], trend_run=sig["spc_trend_run"], target=ind["target"])
    if method == "xmr":
        s = series.dropna(subset=["value"])
        return methods.xmr(s["value"], ind["polarity"], min_points=sig["spc_min_points"],
                           shift_run=sig["spc_shift_run"], trend_run=sig["spc_trend_run"],
                           screen_outliers=sig.get("spc_screen_outliers", True), target=ind["target"])
    return {"state": "unassessed"}


def score(ctx, observations: pd.DataFrame, peers: pd.DataFrame) -> pd.DataFrame:
    inds = ctx.indicators.set_index("id")
    cat = ctx.catalogue.set_index("id")
    orgs = ctx.organisations.set_index("org_code")
    rows = []
    for (org, site, iid), grp in observations.groupby(["org_code", "site", "indicator_id"], sort=False):
        ind = inds.loc[iid].to_dict() | {"id": iid}
        series = grp.sort_values("period_end")
        latest = series.iloc[-1]
        context = ind["domain"] == "Context"
        nat = {"state": "unassessed"} if context else _national(ind, latest, peers, ctx.settings, series)
        loc = {"state": "unassessed"} if context else _local(ind, series, ctx.settings)
        age = (ctx.as_of - latest["period_end"]).days
        fam = cat.loc[ind["catalogue_id"], "family"] if ind["catalogue_id"] in cat.index else ""
        rows.append({
            "org_code": org, "org": orgs.loc[org, "short_name"], "icb": orgs.loc[org, "icb_name"],
            "site": site, "indicator_id": iid, "catalogue_id": ind["catalogue_id"], "family": fam,
            "name": ind["name"], "domain": ind["domain"], "type": ind["type"], "service": ind["service"],
            "unit": ind["unit"], "polarity": ind["polarity"],
            "value": latest["value"], "period_label": latest["period_label"], "period_end": latest["period_end"],
            "comparator_value": latest["comparator_value"], "comparator_label": latest["comparator_label"],
            "published_band": latest["published_band"], "provisional": bool(latest["provisional"]),
            "national_method": ind["national_method"], "national_state": nat["state"],
            "local_method": ind["local_method"], "local_state": loc["state"],
            "assurance": loc.get("assurance", ""),
            "status": "context" if context else combine(nat["state"], loc["state"]),
            "stale": age > ind["stale_after_days"], "age_days": age,
            "points": len(series), "source": latest["source"], "source_url": latest["source_url"],
            "note": latest["note"], "national_detail": nat, "local_detail": loc,
        })
    signals = pd.DataFrame(rows)
    return pd.concat([signals, missing(ctx, signals)], ignore_index=True)


def missing(ctx, signals: pd.DataFrame) -> pd.DataFrame:
    """Catalogue measures expected for an organisation's sector with no data at all."""
    cat = ctx.catalogue
    cat = cat[cat["domain"].isin(ctx.settings["domains"]) & cat["donabedian"].isin(ctx.settings["types"])]
    phases = ctx.settings.get("missing_phases")
    have = set(zip(signals.get("org_code", []), signals.get("catalogue_id", [])))
    rows = []
    for _, org in ctx.organisations.iterrows():
        for _, m in cat.iterrows():
            if org["sector"] not in m["expected_for"].split("|") or (org["org_code"], m["id"]) in have:
                continue
            rows.append({
                "org_code": org["org_code"], "org": org["short_name"], "icb": org["icb_name"], "site": "",
                "indicator_id": "", "catalogue_id": m["id"], "family": m["family"], "name": m["indicator"],
                "domain": m["domain"], "type": m["donabedian"], "service": m["setting"],
                "status": ("missing" if not phases or "phase" not in m or m["phase"] in phases else "closed"),
                "national_state": "", "local_state": "", "stale": False,
                "source": m["source"], "note": f"Access: {m['access']}. Available to team: {m.get('available_to_team', '') or 'unknown'}. "
                        f"Frequency: {m['frequency']}.",
            })
    return pd.DataFrame(rows)
