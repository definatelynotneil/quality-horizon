"""Data-derived distance between indicators, and how broad a trust's signals are.

Run from the repo root:  python analysis/indicator_distance.py [out_dir]
Needs matplotlib and scipy on top of the app's requirements (figures only).

Four similarity maps between indicators, all on national data for acute trusts:
  temporal        within-trust month-to-month co-movement (pairs with SPC signals)
  cross_sectional trusts' average positions over the latest 12 months (pairs with level signals)
  cooc_spc        co-occurrence of SPC concern points across trust-months
  cooc_level      co-occurrence of watch/adverse national positions across trusts
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qhorizon import distance as D  # noqa: E402
from qhorizon.signals import methods as M  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "analysis" / "out"
OUT.mkdir(parents=True, exist_ok=True)

MONTHLY = ["ae_4hr", "ae_12hr_dta", "cwt_fds", "cwt_31d", "cwt_62d", "dm01_6wk", "rtt_18wk", "rtt_52wk",
           "hcai_cdi", "hcai_ecoli", "hcai_kleb", "hcai_mrsa", "hcai_mssa", "hcai_paer", "fft_ae", "fft_ip"]
SLOWER = ["shmi", "qmco_28day", "kh03_ga_occupancy", "nss_raising_concerns", "nss_engagement",
          "nss_recommend_care", "nss_bullying_managers", "nss_bullying_colleagues"]
ALL = MONTHLY + SLOWER
LATEST_ONLY = {"shmi"}  # already a rolling 12-month figure

inds = {i["id"]: i for i in yaml.safe_load((ROOT / "config/indicators.yaml").read_text())}
polarity = {i: inds[i]["polarity"] for i in ALL}
units = {i: inds[i]["unit"] for i in ALL}
units["shmi"] = "rate"                 # observed / expected deaths
units["kh03_ga_occupancy"] = "score"   # beds are not independent trials
units["nss_engagement"] = "score"

tidy = pd.concat([pd.read_csv(f) for f in (ROOT / "data/tidy").glob("*.csv.gz")], ignore_index=True)
acute = set(tidy.loc[tidy.indicator_id == "hcai_cdi", "org_code"]) & \
    set(tidy.loc[(tidy.indicator_id == "ae_4hr") & (tidy.peer_group == "type1"), "org_code"])
local = pd.read_csv(ROOT / "config/organisations.csv")
local = local[local.sector == "acute"].set_index("org_code")["short_name"].to_dict()

P = D.panel(tidy, polarity, units, acute)
print(f"{len(acute)} acute trusts, {len(P):,} trust-periods, {P.indicator_id.nunique()} indicators")


def finish(corr, overlap, factor=1.0):
    return D.shrink(corr, overlap, n_effective_factor=factor)


maps, rels = {}, {}

# ---------------------------------------------------------------- 1. temporal (monthly indicators only)
R = D.residuals(P[P.indicator_id.isin(MONTHLY)])
wide = R.pivot_table(index=["org_code", "month"], columns="indicator_id", values="resid")[MONTHLY]
c, ov = D.pairwise(wide, min_overlap=200)
rels["temporal"] = D.reliability(R)
maps["temporal"] = finish(D.disattenuate(c, rels["temporal"]), ov, 1 / 3)

# ---------------------------------------------------------------- 2. cross-sectional (all indicators, latest 12 months each)
E = D.trust_effects(P, window_months=12, latest_only=LATEST_ONLY)
ew = E.pivot(index="org_code", columns="indicator_id", values="effect")[ALL]
rels["cross_sectional"] = (1 - E.groupby("indicator_id")["noise"].mean() / ew.var()).clip(0.05, 1)
c = ew.rank().corr(min_periods=40)
n = ew.notna().astype(float)
maps["cross_sectional"] = finish(D.disattenuate(c, rels["cross_sectional"]), n.T @ n)

# ---------------------------------------------------------------- 3. signals
raw = tidy[tidy.indicator_id.isin(ALL) & tidy.org_code.isin(acute)].copy()
raw["month"] = pd.to_datetime(raw.period_end).dt.to_period("M")
raw = raw.groupby(["indicator_id", "org_code", "month"], as_index=False)[["value", "numerator", "denominator"]] \
    .agg(lambda s: s.sum(min_count=1))
prop = raw.indicator_id.map(units).eq("proportion") & raw.denominator.gt(0)
raw.loc[prop, "value"] = raw.numerator / raw.denominator


def spc(g: pd.DataFrame, ind: str) -> dict:
    s = g.sort_values("month")
    if units[ind] == "proportion" and s["numerator"].notna().all():
        return M.laney_p(s["numerator"], s["denominator"], polarity[ind])
    return M.xmr(s["value"], polarity[ind])


spc_rows, point_rows = [], []
for (org, ind), g in raw[raw.indicator_id.isin(MONTHLY)].groupby(["org_code", "indicator_id"]):
    res = spc(g, ind)
    spc_rows.append((org, ind, res.get("state", "unassessed")))
    for m, lab in zip(g.sort_values("month")["month"], res.get("point_labels", [])):
        point_rows.append((org, m, ind, lab == "concern"))
spc_states = pd.DataFrame(spc_rows, columns=["org_code", "indicator_id", "state"])
points = pd.DataFrame(point_rows, columns=["org_code", "month", "indicator_id", "concern"])

last = raw.groupby("indicator_id")["month"].transform("max")
age = (last - raw["month"]).apply(lambda x: x.n)
win = raw[(age < 12) & ~raw.indicator_id.isin(LATEST_ONLY) | (age == 0) & raw.indicator_id.isin(LATEST_ONLY)]
level = D.level_states(P, win, units, polarity)

# Signal rules are named so the definition of "adverse" can change without touching the rest.
SIGNAL_RULES = {
    "spc_concern":      (spc_states, lambda st: st == "deteriorating", "temporal"),
    "level_adverse":    (level, lambda st: st == "adverse", "cross_sectional"),
    "level_watch_plus": (level, lambda st: st in ("adverse", "watch"), "cross_sectional"),
}

# ---------------------------------------------------------------- 4. co-occurrence maps
pw = points.pivot_table(index=["org_code", "month"], columns="indicator_id", values="concern", aggfunc="max")
pw = pw.reindex(columns=MONTHLY)
phi, jac_spc, ov = D.cooccurrence(pw, min_overlap=200)
maps["cooc_spc"] = finish(phi, ov, 1 / 6)  # SPC flags come in runs (shift rule), so few independent points
lw = level.assign(flag=level.state.isin(["adverse", "watch"]).astype(float))
lw.loc[level.state == "unassessed", "flag"] = np.nan
lw = lw.pivot(index="org_code", columns="indicator_id", values="flag").reindex(columns=ALL)
phi, jac_level, ov = D.cooccurrence(lw, min_overlap=40)
maps["cooc_level"] = finish(phi, ov)

# ---------------------------------------------------------------- 5. compare maps
def offdiag(a: pd.DataFrame, b: pd.DataFrame) -> float:
    ids = [i for i in a.index if i in b.index]
    iu = np.triu_indices(len(ids), 1)
    x, y = a.loc[ids, ids].to_numpy()[iu], b.loc[ids, ids].to_numpy()[iu]
    return float(np.corrcoef(x, y)[0, 1])


names = list(maps)
agree = pd.DataFrame([[offdiag(maps[a], maps[b]) for b in names] for a in names], index=names, columns=names)

# ---------------------------------------------------------------- 6. breadth and per-signal uniqueness
rows = []
for rule, (states, fn, view) in SIGNAL_RULES.items():
    C = maps[view]
    for org, g in states.groupby("org_code"):
        avail = g.loc[g.state != "unassessed", "indicator_id"].tolist()
        sig = g.loc[g.state.map(fn), "indicator_id"].tolist()
        b = D.breadth(sig, avail, C, draws=1000)
        u = b.pop("uniqueness", {})
        rows.append({"org_code": org, "local": local.get(org, ""), "rule": rule, "map": view,
                     "available": len(avail), **b, "signals": "; ".join(f"{s} ({u.get(s, 1):.2f})" for s in sig)})
B = pd.DataFrame(rows)

# ---------------------------------------------------------------- outputs
for k, m in maps.items():
    m.round(3).to_csv(OUT / f"map_{k}.csv")
pd.DataFrame(rels).round(3).to_csv(OUT / "reliability.csv")
agree.round(3).to_csv(OUT / "map_agreement.csv")
B.round(3).to_csv(OUT / "breadth_by_trust.csv", index=False)
for old in ("corr_temporal_raw.csv", "corr_temporal_final.csv", "corr_cross_sectional_final.csv", "pairs.csv",
            "corr_temporal_1m.csv", "corr_temporal_3m.csv", "corr_temporal_6m.csv"):
    (OUT / old).unlink(missing_ok=True)

print("\nEffective number of independent indicators:")
for k, m in maps.items():
    print(f"  {k:16s} {D.effective_number(m.to_numpy()):5.1f} of {len(m)}")
print("\nAgreement between maps (correlation of off-diagonal entries):")
print(agree.round(2).to_string())
print("\nReliability (cross-sectional), slower indicators:")
print(rels["cross_sectional"].reindex(SLOWER).round(2).to_string())


def top_pairs(m, k=12):
    ids = list(m.index)
    pr = [(m.iloc[i, j], ids[i], ids[j]) for i in range(len(ids)) for j in range(i + 1, len(ids))]
    return ", ".join(f"{a}~{b} {r:.2f}" for r, a, b in sorted(pr, reverse=True)[:k])


for k in maps:
    print(f"\nTop pairs, {k}: {top_pairs(maps[k])}")
print("\nSignal counts:")
print(B[B.k >= 1].groupby("rule").agg(trusts=("org_code", "size"), mean_k=("k", "mean")).round(1).to_string())
print("\nLocal trusts:")
print(B[B.local != ""][["local", "rule", "k", "effective_n", "null_effective_n", "pct_narrower", "signals"]]
      .round(2).to_string(index=False))
nar = B[(B.k >= 3)].sort_values("pct_narrower").groupby("rule").head(3)
print("\nNarrowest sets nationally (k>=3):")
print(nar[["org_code", "rule", "k", "effective_n", "null_effective_n", "pct_narrower", "signals"]].round(2).to_string(index=False))

# ---------------------------------------------------------------- figures
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from scipy.cluster.hierarchy import dendrogram, linkage  # noqa: E402
from scipy.spatial.distance import squareform  # noqa: E402

cmap = LinearSegmentedColormap.from_list("q", ["#4a6fa5", "#ffffff", "#2b2b2b"])
link = linkage(squareform(1 - maps["cross_sectional"].to_numpy(), checks=False), "average")
order = [ALL[i] for i in dendrogram(link, no_plot=True)["leaves"]]
titles = {"temporal": "Move together over time (within trust)", "cross_sectional": "Poor together (across trusts)",
          "cooc_spc": "SPC concerns co-occur (trust-months)", "cooc_level": "Watch/adverse co-occur (across trusts)"}
fig, axes = plt.subplots(2, 2, figsize=(16, 15))
for ax, (k, m) in zip(axes.flat, maps.items()):
    lab = [i for i in order if i in m.index]
    im = ax.imshow(m.loc[lab, lab], cmap=cmap, vmin=-1, vmax=1)
    ax.set_xticks(range(len(lab)), lab, rotation=90, fontsize=7)
    ax.set_yticks(range(len(lab)), lab, fontsize=7)
    ax.set_title(f"{titles[k]}\neffective number {D.effective_number(m.to_numpy()):.1f} of {len(m)}", fontsize=10)
fig.colorbar(im, ax=axes, shrink=0.4, label="similarity (r or phi, corrected and shrunk)")
fig.savefig(OUT / "maps.png", dpi=110, bbox_inches="tight")

fig, ax = plt.subplots(1, 2, figsize=(14, 7))
for a, k in zip(ax, ("temporal", "cross_sectional")):
    m = maps[k]
    dendrogram(linkage(squareform(1 - m.to_numpy(), checks=False), "average"), labels=list(m.index),
               orientation="right", ax=a, color_threshold=0, above_threshold_color="#78206E")
    a.set_title(f"{titles[k]}: tree on 1 − r", fontsize=10)
    a.set_xlabel("1 − r")
fig.savefig(OUT / "trees.png", dpi=110, bbox_inches="tight")
(OUT / "indicator_distance.png").unlink(missing_ok=True)
print("\nWrote", OUT)
