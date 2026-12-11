"""First experiment: data-derived distance between indicators.

Run from the repo root:  python analysis/indicator_distance.py [out_dir]
Needs matplotlib and scipy on top of the app's requirements (figures only).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qhorizon import distance as D  # noqa: E402
from qhorizon.signals import methods as M  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "analysis" / "out"
OUT.mkdir(parents=True, exist_ok=True)

MONTHLY = ["ae_4hr", "ae_12hr_dta", "cwt_fds", "cwt_31d", "cwt_62d", "dm01_6wk", "rtt_18wk", "rtt_52wk",
           "hcai_cdi", "hcai_ecoli", "hcai_kleb", "hcai_mrsa", "hcai_mssa", "hcai_paer", "fft_ae", "fft_ip"]

inds = {i["id"]: i for i in yaml.safe_load((ROOT / "config/indicators.yaml").read_text())}
polarity = {i: inds[i]["polarity"] for i in MONTHLY}
units = {i: inds[i]["unit"] for i in MONTHLY}
names = {i: inds[i]["name"] for i in MONTHLY}

tidy = pd.concat([pd.read_csv(f) for f in (ROOT / "data/tidy").glob("*.csv.gz")], ignore_index=True)
# acute trusts: those reporting HCAI (trust-apportioned, acute only) and type 1 A&E
acute = set(tidy.loc[tidy.indicator_id == "hcai_cdi", "org_code"]) & \
    set(tidy.loc[(tidy.indicator_id == "ae_4hr") & (tidy.peer_group == "type1"), "org_code"])
local = pd.read_csv(ROOT / "config/organisations.csv")
local = local[local.sector == "acute"].set_index("org_code")["short_name"].to_dict()

P = D.panel(tidy, polarity, units, acute)
R = D.residuals(P)
print(f"{len(acute)} acute trusts, {len(P):,} trust-months, {P.month.min()} to {P.month.max()}")

# ---------------------------------------------------------------- temporal (moving together over time)
wide = R.pivot_table(index=["org_code", "month"], columns="indicator_id", values="resid")[MONTHLY]
corr_raw, overlap = D.pairwise(wide, min_overlap=200)
rel = D.reliability(R)
corr_dis = D.disattenuate(corr_raw, rel)
# residuals are autocorrelated within trusts; treat each trust-month as ~1/3 of an independent point
corr_t = D.shrink(corr_dis, overlap, n_effective_factor=1 / 3)

# bootstrap over trusts for stability of r
rng = np.random.default_rng(1)
trusts = np.array(sorted(acute))
boots = []
for b in range(200):
    pick = rng.choice(trusts, len(trusts), replace=True)
    w = pd.concat([wide.xs(t, level="org_code", drop_level=False) for t in pick if t in wide.index.get_level_values(0)])
    boots.append(D.disattenuate(w.corr(min_periods=200), rel).to_numpy())
boots = np.array(boots)
lo, hi = np.nanpercentile(boots, [5, 95], axis=0)

# ---------------------------------------------------------------- cross-sectional (go wrong in the same trusts)
common = pd.period_range("2025-10", "2026-09", freq="M")
E = D.trust_effects(P, common)
ew = E.pivot(index="org_code", columns="indicator_id", values="effect")[MONTHLY]
rel_x = (1 - E.groupby("indicator_id")["noise"].mean() / ew.var()).clip(0.05, 1)
corr_x_raw = ew.rank().corr(min_periods=40)
corr_x = D.shrink(D.disattenuate(corr_x_raw, rel_x), pd.DataFrame(ew.notna().astype(float).T @ ew.notna().astype(float)))

# ---------------------------------------------------------------- signals (SPC, MDC rules, latest point)
SIGNAL_RULE = "spc_concern_latest"   # pluggable: see signal_rules below


def spc(series: pd.DataFrame, ind: str) -> str:
    s = series.sort_values("month")
    if units[ind] == "proportion" and s["numerator"].notna().all():
        res = M.laney_p(s["numerator"], s["denominator"], polarity[ind])
    else:
        res = M.xmr(s["value"], polarity[ind])
    return res.get("state", "unassessed")


signal_rules = {
    "spc_concern_latest": lambda st: st == "deteriorating",
}

raw = tidy[tidy.indicator_id.isin(MONTHLY) & tidy.org_code.isin(acute)].copy()
raw["month"] = pd.to_datetime(raw.period_end).dt.to_period("M")
raw = raw.groupby(["indicator_id", "org_code", "month"], as_index=False)[["value", "numerator", "denominator"]].sum(min_count=1)
raw["value"] = np.where(raw.indicator_id.map(units) == "proportion", raw.numerator / raw.denominator, raw.value)
states = raw.groupby(["org_code", "indicator_id"]).apply(lambda g: spc(g, g.name[1])).rename("state").reset_index()
states["signal"] = states.state.map(signal_rules[SIGNAL_RULE])

rows = []
for org, g in states.groupby("org_code"):
    avail = g.loc[g.state != "unassessed", "indicator_id"].tolist()
    sig = g.loc[g.signal, "indicator_id"].tolist()
    for view, C in (("temporal", corr_t), ("cross_sectional", corr_x)):
        b = D.breadth(sig, avail, C, draws=1000)
        rows.append({"org_code": org, "local": local.get(org, ""), "view": view, "available": len(avail),
                     "signals": ", ".join(sig), **b})
B = pd.DataFrame(rows)

# ---------------------------------------------------------------- outputs
def save(df, name):
    df.round(3).to_csv(OUT / name)


save(corr_raw, "corr_temporal_raw.csv")
save(corr_t, "corr_temporal_final.csv")
save(corr_x, "corr_cross_sectional_final.csv")
save(pd.DataFrame({"reliability_temporal": rel, "reliability_cross_sectional": rel_x}), "reliability.csv")
B.to_csv(OUT / "breadth_by_trust.csv", index=False)

iu = np.triu_indices(len(MONTHLY), 1)
pairs = pd.DataFrame({"a": np.array(MONTHLY)[iu[0]], "b": np.array(MONTHLY)[iu[1]],
                      "r_raw": corr_raw.to_numpy()[iu], "r_final": corr_t.to_numpy()[iu],
                      "boot_lo": lo[iu], "boot_hi": hi[iu], "overlap": overlap.to_numpy()[iu],
                      "r_cross": corr_x.to_numpy()[iu]})
pairs.sort_values("r_final", ascending=False).round(3).to_csv(OUT / "pairs.csv", index=False)

print("\nReliability (share of residual variance that is not sampling noise):")
print(pd.DataFrame({"temporal": rel, "cross": rel_x}).round(2).to_string())
print("\nTop pairs (temporal):")
print(pairs.sort_values("r_final", ascending=False).head(15).round(2).to_string(index=False))
print("\nEffective number of independent indicators among all 16:",
      round(D.effective_number(corr_t.to_numpy()), 1), "(temporal),",
      round(D.effective_number(corr_x.to_numpy()), 1), "(cross-sectional)")
sb = B[B.k >= 2]
print(f"\nTrusts with 2+ SPC concern signals: {sb.org_code.nunique()} of {B.org_code.nunique()}")
print(sb[sb.view == "temporal"][["k", "effective_n", "null_effective_n", "pct_narrower"]].describe().round(2).to_string())
print("\nLocal trusts:")
print(B[B.local != ""][["local", "view", "available", "k", "effective_n", "mean_distance", "null_effective_n", "pct_narrower", "signals"]].round(2).to_string(index=False))

# figures
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from scipy.cluster.hierarchy import dendrogram, linkage  # noqa: E402
from scipy.spatial.distance import squareform  # noqa: E402

cmap = LinearSegmentedColormap.from_list("q", ["#12501B", "#ffffff", "#BF4F14"])
fig, axes = plt.subplots(1, 3, figsize=(20, 7), gridspec_kw={"width_ratios": [1, 1, 0.8]})
for ax, C, title in ((axes[0], corr_t, "Moving together over time (within trust)"),
                     (axes[1], corr_x, "Going wrong in the same trusts (cross-sectional)")):
    order = dendrogram(linkage(squareform(1 - C.to_numpy(), checks=False), "average"), no_plot=True)["leaves"]
    lab = [MONTHLY[i] for i in order]
    im = ax.imshow(C.loc[lab, lab], cmap=cmap, vmin=-1, vmax=1)
    ax.set_xticks(range(len(lab)), lab, rotation=90, fontsize=8)
    ax.set_yticks(range(len(lab)), lab, fontsize=8)
    ax.set_title(title, fontsize=11)
fig.colorbar(im, ax=axes[:2], shrink=0.6, label="r (corrected, shrunk)")
dendrogram(linkage(squareform(1 - corr_t.to_numpy(), checks=False), "average"), labels=MONTHLY,
           orientation="right", ax=axes[2], color_threshold=0, above_threshold_color="#78206E")
axes[2].set_title("Temporal: average-linkage tree on 1 − r", fontsize=11)
axes[2].set_xlabel("1 − r")
fig.savefig(OUT / "indicator_distance.png", dpi=130, bbox_inches="tight")
print("\nWrote", OUT)

# ---------------------------------------------------------------- time scale: does co-movement show at longer horizons?
print("\nTime scale check (temporal view, residuals averaged over k months):")
scale_rows = []
for k in (1, 3, 6):
    Rk = R.copy()
    Rk["block"] = Rk["month"].apply(lambda m: (m.year * 12 + m.month - 1) // k)
    g = Rk.groupby(["indicator_id", "org_code", "block"])
    agg = g.agg(resid=("resid", "mean"), noise=("resid_noise", "mean"), n=("resid", "size")).reset_index()
    agg["resid_noise"] = agg["noise"] / agg["n"]
    wk = agg.pivot_table(index=["org_code", "block"], columns="indicator_id", values="resid")[MONTHLY]
    ck, ok = D.pairwise(wk, min_overlap=max(40, 200 // k))
    relk = D.reliability(agg)
    Ck = D.shrink(D.disattenuate(ck, relk), ok, n_effective_factor=1 / 2)
    Ck.round(3).to_csv(OUT / f"corr_temporal_{k}m.csv")
    top = ", ".join(f"{a}~{b} {Ck.loc[a, b]:.2f}" for a, b in
                    sorted(((a, b) for i, a in enumerate(MONTHLY) for b in MONTHLY[i + 1:]),
                           key=lambda ab: -Ck.loc[ab[0], ab[1]])[:6])
    print(f"  {k}-month blocks: effective number {D.effective_number(Ck.to_numpy()):.1f} of 16; "
          f"noisy: {D.noisy(relk)}; top: {top}")
