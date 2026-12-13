"""Data-derived distance between indicators, and how broad a set of signals is.

Experimental (Dec 2026). The idea: indicators whose month-to-month movements
are correlated carry overlapping information. When a trust has adverse signals
on several indicators, the *effective number of independent signals* among them
says whether the signals describe one narrow problem (close to 1) or several
separate ones (close to the number of signals).

Steps
  1. ``panel``: one row per (indicator, trust, month); values oriented so that
     higher always means worse, with the sampling variance of each value.
  2. ``residuals``: remove each trust's own level and each month's national
     level (two-way demeaning). What is left is how the trust moved relative to
     its usual position and to the rest of England that month.
  3. ``correlation``: pooled pairwise correlation of the residuals across all
     trust-months both indicators share. Optionally corrected for sampling noise
     (disattenuation) and shrunk towards the identity.
  4. ``breadth``: effective number of independent signals for a set of
     indicators (participation ratio of the correlation sub-matrix), compared
     with random sets of the same size drawn from the indicators that trust has.

Only numpy and pandas are used so the app can import this module.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

WORSE = {"lower_is_better": 1.0, "higher_is_better": -1.0}


# --------------------------------------------------------------------------- 1. panel
def panel(tidy: pd.DataFrame, polarity: dict[str, str], units: dict[str, str],
          orgs: set[str] | None = None, fixed_rate_denominator: bool = True) -> pd.DataFrame:
    """Tidy observations -> oriented panel with sampling variance.

    ``units`` maps indicator id to "proportion" (value = numerator/denominator),
    "rate" (value = numerator/denominator * scale, Poisson count; an observed /
    expected ratio such as SHMI is a rate with scale 1) or "score" (no sampling
    model, e.g. a survey scale score or bed occupancy).

    ``fixed_rate_denominator``: rates are recomputed with each trust's average
    denominator. Rates that share a denominator (e.g. all HCAI organisms per
    bed-day) otherwise move together whenever the denominator moves, which shows
    up as a strong but spurious correlation between them.
    """
    d = tidy[tidy["indicator_id"].isin(polarity)].copy()
    if orgs is not None:
        d = d[d["org_code"].isin(orgs)]
    d["month"] = pd.to_datetime(d["period_end"]).dt.to_period("M")
    d = d.dropna(subset=["value"])
    is_score = d["indicator_id"].map(units).eq("score")
    d = d[is_score | (d["denominator"] > 0)]
    if fixed_rate_denominator:
        is_rate = d["indicator_id"].map(units).eq("rate") & (d["numerator"] > 0)
        scale = (d["value"] / d["numerator"] * d["denominator"]).where(is_rate)
        scale = scale.groupby(d["indicator_id"]).transform("median")
        mean_den = d.groupby(["indicator_id", "org_code"])["denominator"].transform("mean")
        rate_rows = d["indicator_id"].map(units).eq("rate")
        d.loc[rate_rows, "denominator"] = mean_den[rate_rows]
        d.loc[rate_rows, "value"] = (d["numerator"] / d["denominator"] * scale)[rate_rows]
    var = pd.Series(np.nan, index=d.index)
    kind = d["indicator_id"].map(units)
    prop = kind.eq("proportion")
    p = d["value"].clip(0, 1)
    var[prop] = (p * (1 - p) / d["denominator"])[prop]
    rate = kind.eq("rate")
    # rate = k / E * scale  ->  var = k * (scale / E)^2 = rate * scale / E
    sc = (d["value"] * d["denominator"] / d["numerator"].replace(0, np.nan))
    sc = sc.groupby(d["indicator_id"]).transform("median")
    var[rate] = (d["numerator"] * (sc / d["denominator"]) ** 2)[rate]
    var[kind.eq("score")] = 0.0  # no sampling model: treated as measured without noise
    d["sampling_var"] = var
    d["y"] = d["value"] * d["indicator_id"].map(lambda i: WORSE[polarity[i]])
    d = d.groupby(["indicator_id", "org_code", "month"], as_index=False).agg(
        y=("y", "mean"), sampling_var=("sampling_var", "mean"))
    return d


# --------------------------------------------------------------------------- 2. residuals
def residuals(p: pd.DataFrame, iterations: int = 20) -> pd.DataFrame:
    """Two-way (trust and month) demeaning per indicator, for unbalanced panels."""
    out = []
    for ind, g in p.groupby("indicator_id"):
        g = g.copy()
        r = g["y"] - g["y"].mean()
        for _ in range(iterations):
            r = r - r.groupby(g["org_code"]).transform("mean")
            r = r - r.groupby(g["month"]).transform("mean")
        # degrees of freedom: a trust's residuals sum to zero, so the sampling
        # noise left in each residual is about (1 - 1/T) of the raw noise
        t = g.groupby("org_code")["month"].transform("size")
        g["resid"] = r
        g["resid_noise"] = g["sampling_var"] * (1 - 1 / t)
        out.append(g)
    return pd.concat(out, ignore_index=True)


def trust_effects(p: pd.DataFrame, months: pd.PeriodIndex | None = None, window_months: int | None = None,
                  latest_only: set[str] = frozenset()) -> pd.DataFrame:
    """Cross-sectional view: each trust's average position after removing month
    means. Columns indicator_id, org_code, effect, noise.

    ``months`` restricts to fixed months; ``window_months`` instead takes each
    indicator's own latest N months (so annual and quarterly indicators get
    their latest values); ``latest_only`` indicators use their latest period
    only (e.g. SHMI, which is already a rolling 12 months)."""
    if months is not None:
        p = p[p["month"].isin(months)]
    if window_months is not None:
        last = p.groupby("indicator_id")["month"].transform("max")
        age = (last - p["month"]).apply(lambda x: x.n)
        keep = age < window_months
        keep[p["indicator_id"].isin(latest_only)] = (age == 0)[p["indicator_id"].isin(latest_only)]
        p = p[keep]
    p = p.copy()
    p["dev"] = p["y"] - p.groupby(["indicator_id", "month"])["y"].transform("mean")
    g = p.groupby(["indicator_id", "org_code"])
    e = g.agg(effect=("dev", "mean"), noise=("sampling_var", "mean"), n=("dev", "size")).reset_index()
    e["noise"] = e["noise"] / e["n"]
    return e


# --------------------------------------------------------------------------- 3. correlation
def reliability(r: pd.DataFrame, value: str = "resid", noise: str = "resid_noise") -> pd.Series:
    """Share of residual variance that is not sampling noise, per indicator."""
    g = r.groupby("indicator_id")
    rel = 1 - g[noise].mean() / g[value].var()
    return rel.clip(lower=0.05, upper=1.0)


def pairwise(wide: pd.DataFrame, min_overlap: int = 100) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Pairwise Pearson correlation of columns, with the overlap count for each pair."""
    cols = wide.columns
    n = wide.notna().astype(float)
    overlap = pd.DataFrame(n.T.to_numpy() @ n.to_numpy(), index=cols, columns=cols)
    corr = wide.corr(min_periods=min_overlap)
    return corr, overlap


def disattenuate(corr: pd.DataFrame, rel: pd.Series, min_reliability: float = 0.3) -> pd.DataFrame:
    """Correct correlations for sampling noise: r / sqrt(rel_i * rel_j).

    Indicators below ``min_reliability`` are left uncorrected: when an
    indicator is mostly noise the correction blows small, noisy r values up
    towards 1. Their correlations stay near 0, which means "can't tell", not
    "independent"; see ``noisy``.
    """
    rr = rel.reindex(corr.index)
    s = np.sqrt(np.where(rr >= min_reliability, rr, 1.0))
    c = np.clip(corr.to_numpy() / np.outer(s, s), -0.99, 0.99)
    np.fill_diagonal(c, 1.0)
    return pd.DataFrame(c, index=corr.index, columns=corr.columns)


def nearest_correlation(c: np.ndarray, floor: float = 1e-4) -> np.ndarray:
    """Clip negative eigenvalues and rescale to unit diagonal (simple, not Higham)."""
    w, v = np.linalg.eigh((c + c.T) / 2)
    m = (v * np.maximum(w, floor)) @ v.T
    d = np.sqrt(np.diag(m))
    return m / np.outer(d, d)


def shrink(corr: pd.DataFrame, overlap: pd.DataFrame, n_effective_factor: float = 1.0) -> pd.DataFrame:
    """Shrink each r towards 0 by how much it could be noise given its overlap.

    Uses r * max(0, 1 - 1 / (n_eff * r^2)), a James-Stein style rule on the
    Fisher-z scale's variance 1/n. ``n_effective_factor`` (<1) allows for
    residual autocorrelation within trusts. Missing pairs become 0.
    """
    r = corr.fillna(0.0).to_numpy()
    n = np.maximum(overlap.to_numpy() * n_effective_factor, 4.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        factor = np.where(r != 0, np.maximum(0.0, 1 - 1 / (n * r ** 2)), 0.0)
    s = r * factor
    np.fill_diagonal(s, 1.0)
    s = nearest_correlation(s)
    return pd.DataFrame(s, index=corr.index, columns=corr.columns)


def noisy(rel: pd.Series, min_reliability: float = 0.3) -> list[str]:
    """Indicators too dominated by sampling noise to place on the map."""
    return sorted(rel[rel < min_reliability].index)


def cooccurrence(flags: pd.DataFrame, min_overlap: int = 30) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Similarity of binary signal flags (rows = units or unit-months, columns =
    indicators, values 0/1/NaN). Returns (phi, jaccard, overlap). Phi is the
    Pearson correlation of the flags, so it slots into the same breadth tools."""
    f = flags.astype(float)
    phi, overlap = pairwise(f, min_overlap=min_overlap)
    a = f.fillna(0).to_numpy()
    both = a.T @ a
    either = (a.sum(0)[:, None] + a.sum(0)[None, :] - both)
    with np.errstate(divide="ignore", invalid="ignore"):
        jac = np.where(either > 0, both / either, np.nan)
    jac = pd.DataFrame(jac, index=f.columns, columns=f.columns)
    return phi, jac, overlap


def level_states(_unused, tidy_window: pd.DataFrame, units: dict[str, str], polarity: dict[str, str],
                 outer_z: float = 3.09, inner_z: float = 1.96) -> pd.DataFrame:
    """National position of each trust on each indicator over a window: funnel
    (overdispersed) for proportions and rates, robust z-score for scores.
    ``tidy_window`` holds org_code, indicator_id, numerator, denominator, value
    already restricted to each indicator's window. Returns org_code,
    indicator_id, state (adverse / watch / within / favourable / unassessed)."""
    from qhorizon.signals import methods as M
    rows = []
    for ind, g in tidy_window.groupby("indicator_id"):
        if units[ind] == "score":
            v = g.groupby("org_code")["value"].mean()
            med = v.median()
            mad = (v - med).abs().median() * 1.4826
            z = (v - med) / mad * WORSE[polarity[ind]]
            for org, zz in z.items():
                st = "adverse" if zz > outer_z else "watch" if zz > inner_z else "favourable" if zz < -outer_z else "within"
                rows.append((org, ind, st))
            continue
        pooled = g.groupby("org_code", as_index=False)[["numerator", "denominator"]].sum()
        fn = M.funnel_proportion if units[ind] == "proportion" else M.funnel_rate
        for _, r in pooled.iterrows():
            kw = {"per": 1.0} if units[ind] == "rate" else {}
            res = fn(pooled, r["numerator"], r["denominator"], polarity[ind], outer_z=outer_z, inner_z=inner_z, **kw)
            rows.append((r["org_code"], ind, res["state"]))
    return pd.DataFrame(rows, columns=["org_code", "indicator_id", "state"])


# --------------------------------------------------------------------------- 4. breadth
def effective_number(c: np.ndarray) -> float:
    """Participation ratio of a correlation matrix: k^2 / sum(r_ij^2).
    1 when all signals are identical, k when they are uncorrelated."""
    c = np.asarray(c, float)
    k = len(c)
    if k == 0:
        return 0.0
    return float(k ** 2 / (c ** 2).sum())


def mean_distance(c: np.ndarray, absolute: bool = False) -> float:
    """Mean pairwise 1 - r (or 1 - |r|) over distinct pairs."""
    c = np.asarray(c, float)
    k = len(c)
    if k < 2:
        return float("nan")
    iu = np.triu_indices(k, 1)
    r = np.abs(c[iu]) if absolute else c[iu]
    return float((1 - r).mean())


def uniqueness(c: np.ndarray) -> np.ndarray:
    """For each signal in a set, the share of its variation NOT explained by the
    other signals in the set: 1 - R^2 = 1 / (C^-1)_ii. 1 means it carries its own
    information; near 0 means the others already tell the same story."""
    c = np.asarray(c, float)
    if len(c) < 2:
        return np.ones(len(c))
    return 1.0 / np.diag(np.linalg.inv(c))


def breadth(signals: list[str], available: list[str], corr: pd.DataFrame,
            draws: int = 2000, seed: int = 0) -> dict:
    """Breadth of one trust's signals against random sets from its own indicators.

    Returns the effective number of independent signals, mean 1 - r, and where
    each sits in the null distribution (share of random sets that are *narrower*).
    """
    signals = [s for s in signals if s in corr.index]
    available = [a for a in available if a in corr.index]
    k = len(signals)
    out = {"k": k, "effective_n": float("nan"), "mean_distance": float("nan"),
           "null_effective_n": float("nan"), "pct_narrower": float("nan")}
    if k < 2:
        if k == 1:
            out["effective_n"] = 1.0
        return out
    sub = corr.loc[signals, signals].to_numpy()
    out["effective_n"] = effective_number(sub)
    out["mean_distance"] = mean_distance(sub)
    out["uniqueness"] = dict(zip(signals, np.round(uniqueness(sub), 3)))
    if len(available) > k:
        rng = np.random.default_rng(seed)
        full = corr.loc[available, available].to_numpy()
        null = np.array([effective_number(full[np.ix_(idx, idx)]) for idx in
                         (rng.choice(len(available), k, replace=False) for _ in range(draws))])
        out["null_effective_n"] = float(null.mean())
        # mid-rank with a tolerance, so sets that tie with most random sets (e.g. two
        # unrelated signals, which always give about 2.0) land in the middle, not an extreme
        tol = 0.02 * k
        below = (null < out["effective_n"] - tol).mean()
        tie = (np.abs(null - out["effective_n"]) <= tol).mean()
        out["pct_narrower"] = float(below + tie / 2)
    return out
