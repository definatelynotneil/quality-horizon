"""Signal breadth: how much unique information a trust's signals carry, and which
groups ("stories") they fall into.

Two maps of similarity between indicators are learnt from national data for
acute trusts (see qhorizon/distance.py and analysis/README.md):

  temporal         do two indicators get worse *together, month to month* within a trust?
                   Used for change signals (SPC deteriorating).
  cross_sectional  are trusts that are poor on one also poor on the other?
                   Used for level signals (worse than England).

``build`` makes the maps (slow, run by scripts/build_breadth_maps.py) and
``assess`` reads a trust's signals against them (fast, used by the app).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from qhorizon import distance as D
from qhorizon.signals import methods as M

MAPS = ("temporal", "cross_sectional")
MODES = {
    "change": {"label": "Change (getting worse locally)", "map": "temporal"},
    "level": {"label": "Level (worse than England)", "map": "cross_sectional"},
}


# --------------------------------------------------------------------------- build (offline)
def _units(indicators: pd.DataFrame, cfg: dict) -> tuple[dict, dict]:
    ind = indicators.set_index("id")
    ids = cfg["temporal_indicators"] + cfg["cross_sectional_extra"]
    polarity = {i: ind.loc[i, "polarity"] for i in ids}
    units = {i: ind.loc[i, "unit"] for i in ids}
    units.update(cfg.get("unit_overrides", {}))
    return polarity, units


def peer_trusts(tidy: pd.DataFrame) -> set[str]:
    """Acute trusts: report trust-apportioned HCAI and run a type 1 A&E."""
    return set(tidy.loc[tidy.indicator_id == "hcai_cdi", "org_code"]) & \
        set(tidy.loc[(tidy.indicator_id == "ae_4hr") & (tidy.peer_group == "type1"), "org_code"])


def _national_signals(tidy, trusts, polarity, units, cfg, sig) -> pd.DataFrame:
    """Change and level signals for every peer trust, using the app's SPC settings."""
    temporal = cfg["temporal_indicators"]
    allids = temporal + cfg["cross_sectional_extra"]
    raw = tidy[tidy.indicator_id.isin(allids) & tidy.org_code.isin(trusts)].copy()
    raw["month"] = pd.to_datetime(raw.period_end).dt.to_period("M")
    raw = raw.groupby(["indicator_id", "org_code", "month"], as_index=False)[["value", "numerator", "denominator"]] \
        .agg(lambda s: s.sum(min_count=1))
    prop = raw.indicator_id.map(units).eq("proportion") & raw.denominator.gt(0)
    raw.loc[prop, "value"] = raw.numerator / raw.denominator
    kw = dict(min_points=sig["spc_min_points"], shift_run=sig["spc_shift_run"], trend_run=sig["spc_trend_run"])
    rows = []
    for (org, ind), g in raw[raw.indicator_id.isin(temporal)].groupby(["org_code", "indicator_id"]):
        s = g.sort_values("month")
        if units[ind] == "proportion" and s.numerator.notna().all():
            res = M.laney_p(s.numerator, s.denominator, polarity[ind], baseline_points=sig["spc_baseline_points"], **kw)
        else:
            res = M.xmr(s.value, polarity[ind], **kw)
        rows.append((org, ind, "change", res.get("state", "unassessed")))
    last = raw.groupby("indicator_id")["month"].transform("max")
    age = (last - raw["month"]).apply(lambda x: x.n)
    latest_only = raw.indicator_id.isin(cfg.get("latest_only", []))
    win = raw[((age < 12) & ~latest_only) | ((age == 0) & latest_only)]
    lv = D.level_states(None, win, units, polarity, outer_z=sig["funnel_outer_z"], inner_z=sig["funnel_inner_z"])
    rows += [(r.org_code, r.indicator_id, "level", r.state) for r in lv.itertuples()]
    return pd.DataFrame(rows, columns=["org_code", "indicator_id", "mode", "state"])


def build(tidy: pd.DataFrame, indicators: pd.DataFrame, settings: dict) -> dict:
    """Learn both maps from national data; also national signals for the CQC check."""
    cfg = settings["breadth"]
    polarity, units = _units(indicators, cfg)
    temporal = cfg["temporal_indicators"]
    allids = temporal + cfg["cross_sectional_extra"]
    trusts = peer_trusts(tidy)
    P = D.panel(tidy, polarity, units, trusts)
    minrel = cfg.get("min_reliability", 0.3)

    R = D.residuals(P[P.indicator_id.isin(temporal)])
    wide = R.pivot_table(index=["org_code", "month"], columns="indicator_id", values="resid").reindex(columns=temporal)
    c, ov = D.pairwise(wide, min_overlap=200)
    rel_t = D.reliability(R)
    m_t = D.shrink(D.disattenuate(c, rel_t, minrel), ov, n_effective_factor=1 / 3)

    E = D.trust_effects(P, window_months=12, latest_only=set(cfg.get("latest_only", [])))
    ew = E.pivot(index="org_code", columns="indicator_id", values="effect").reindex(columns=allids)
    rel_x = (1 - E.groupby("indicator_id")["noise"].mean() / ew.var()).clip(0.05, 1)
    n = ew.notna().astype(float)
    m_x = D.shrink(D.disattenuate(ew.rank().corr(min_periods=40), rel_x, minrel), n.T @ n)

    nat = _national_signals(tidy, trusts, polarity, units, cfg, settings["signals"])
    meta = {
        "built": pd.Timestamp.now().strftime("%Y-%m-%d"),
        "peer_trusts": len(trusts),
        "data_to": {k: str(v) for k, v in P.groupby("indicator_id")["month"].max().items()},
        "noisy": {"temporal": D.noisy(rel_t, minrel), "cross_sectional": D.noisy(rel_x, minrel)},
        "effective_number": {"temporal": D.effective_number(m_t.to_numpy()),
                             "cross_sectional": D.effective_number(m_x.to_numpy())},
    }
    return {"maps": {"temporal": m_t, "cross_sectional": m_x},
            "reliability": pd.DataFrame({"temporal": rel_t, "cross_sectional": rel_x}),
            "national_signals": nat, "meta": meta}


def save(built: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for k, m in built["maps"].items():
        m.round(4).to_csv(folder / f"map_{k}.csv")
    built["reliability"].round(4).to_csv(folder / "reliability.csv")
    built["national_signals"].to_csv(folder / "national_signals.csv.gz", index=False)
    (folder / "meta.json").write_text(json.dumps(built["meta"], indent=2))


def load(folder: Path) -> dict | None:
    if not (folder / "meta.json").exists():
        return None
    return {"maps": {k: pd.read_csv(folder / f"map_{k}.csv", index_col=0) for k in MAPS},
            "reliability": pd.read_csv(folder / "reliability.csv", index_col=0),
            "national_signals": pd.read_csv(folder / "national_signals.csv.gz"),
            "meta": json.loads((folder / "meta.json").read_text())}


# --------------------------------------------------------------------------- assess (app)
def story_groups(corr: pd.DataFrame, cut: float) -> pd.Series:
    """Group every indicator on a map by cutting its average-linkage tree on 1 - r
    at height ``cut``. Groups are fixed across trusts, so "story 3" means the
    same thing everywhere."""
    d = squareform(np.clip(1 - corr.to_numpy(), 0, 2), checks=False)
    labels = fcluster(linkage(d, "average"), t=cut, criterion="distance")
    return pd.Series(labels, index=corr.index, name="group")


def is_signal(states: pd.Series, mode: str, level_states: list[str]) -> pd.Series:
    if mode == "change":
        return states.eq("deteriorating")
    return states.isin(level_states)


def assess(signals: list[str], available: list[str], corr: pd.DataFrame, groups: pd.Series,
           names: dict[str, str], cluster_of: dict[str, str], draws: int = 1000) -> dict:
    """Breadth of one trust's signals plus their stories.

    Signals on the map are grouped by the map's tree. Signals not on the map
    ("unplaced", e.g. CQC patient survey questions) are grouped by their
    catalogue cluster instead, and are not counted in the effective number."""
    placed = [s for s in signals if s in corr.index]
    unplaced = [s for s in signals if s not in corr.index]
    b = D.breadth(placed, [a for a in available if a in corr.index], corr, draws=draws)
    uniq = b.pop("uniqueness", None) or {s: 1.0 for s in placed}
    stories = []
    if placed:
        for g, members in pd.Series(placed, dtype=object).groupby(groups.reindex(placed).to_numpy()):
            members = list(members)
            everyone = list(groups[groups == g].index)
            # theme from the trust's own signals in this story (catalogue clusters)
            theme = pd.Series([cluster_of.get(i, "") for i in members]).replace("", np.nan).dropna()
            stories.append({"theme": theme.mode().iloc[0] if len(theme) else "",
                            "signals": [(m, names.get(m, m), float(uniq.get(m, 1.0))) for m in members],
                            "group_size": len(everyone), "basis": "data",
                            "related": [names.get(i, i) for i in everyone if i not in members]})
    if unplaced:
        key = pd.Series([cluster_of.get(u) or "Other" for u in unplaced])
        for theme, members in pd.Series(unplaced, dtype=object).groupby(key):
            stories.append({"theme": theme, "signals": [(m, names.get(m, m), None) for m in members],
                            "group_size": 0, "basis": "catalogue"})
    for s in stories:
        first = s["signals"][0][1]
        more = len(s["signals"]) - 1
        s["story"] = f"{s['theme'] or first}: {first}" + (f" + {more} more" if more else "")
    stories.sort(key=lambda s: (s["basis"] != "data", -len(s["signals"])))
    return {**b, "k": len(signals), "placed": len(placed), "unplaced": len(unplaced),
            "effective_n": b["effective_n"] if placed else float("nan"), "stories": stories}


def cqc_check(built: dict, cqc: pd.DataFrame, mode: str, level_states: list[str], cut: float,
              domain: str = "cqc_well_led", draws: int = 300) -> dict:
    """Do trusts with broader signal sets have worse CQC ratings? Spearman
    correlations of rating (1 inadequate .. 4 outstanding) with signal count,
    effective number and number of stories, over peer trusts."""
    corr = built["maps"][MODES[mode]["map"]]
    groups = story_groups(corr, cut)
    nat = built["national_signals"]
    nat = nat[nat["mode"] == mode]
    rows = []
    for org, g in nat.groupby("org_code"):
        sig = g.loc[is_signal(g.state, mode, level_states), "indicator_id"].tolist()
        avail = g.loc[g.state != "unassessed", "indicator_id"].tolist()
        b = D.breadth(sig, avail, corr, draws=draws)
        rows.append({"org_code": org, "k": len(sig), "effective_n": b["effective_n"] if sig else 0.0,
                     "stories": groups.reindex(sig).nunique() if sig else 0})
    t = pd.DataFrame(rows)
    r = cqc[cqc.indicator_id == domain].sort_values("period_end").groupby("org_code").last()
    t = t.join(r[["value", "period_end"]], on="org_code").dropna(subset=["value"])
    t["effective_n"] = t["effective_n"].fillna(0)
    out = {"domain": domain, "trusts": len(t),
           "median_rating_year": int(pd.to_datetime(t["period_end"]).dt.year.median()) if len(t) else None}
    for col in ("k", "effective_n", "stories"):
        out[col] = float(t[col].corr(t["value"], method="spearman")) if len(t) > 10 else float("nan")
    return out
