"""Statistical and rule-based signal methods.

National position (one period, compared with peers or a published judgement):
  * funnel_proportion  - funnel plot against all England providers, with
                         overdispersion (Spiegelhalter 2005, Stat Med 24:1185)
  * published_band     - a band the publisher already assigned (e.g. CQC surveys)
  * registry_limits    - inside/outside control limits from a registry (e.g. NJR)
  * comparator_gap     - relative gap to a published average; can only reach "watch"

Local change (the organisation against its own history):
  * laney_p            - p' chart for proportions with a numerator and denominator
  * xmr                - individuals chart where only a value is available
  Both use the Making Data Count special-cause rules (see ``special_cause``).

Every function returns plain dicts so results are easy to test and to chart.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

WORSE = {"lower_is_better": 1, "higher_is_better": -1}


def _direction(polarity: str) -> int:
    """+1 if higher values are worse, -1 if lower values are worse, 0 if neutral."""
    return WORSE.get(polarity, 0)


# --------------------------------------------------------------------------- national
def funnel_proportion(peers: pd.DataFrame, target_k: float, target_n: float, polarity: str,
                      outer_z: float = 3.09, inner_z: float = 1.96,
                      overdispersion: str = "additive", winsorise: float = 0.10) -> dict:
    """Place one provider on a funnel built from ``peers`` (columns numerator, denominator)."""
    peers = peers[(peers["denominator"] > 0)].dropna(subset=["numerator", "denominator"])
    k, n = peers["numerator"].to_numpy(float), peers["denominator"].to_numpy(float)
    m = len(n)
    if m < 10 or not target_n:
        return {"state": "unassessed", "reason": "fewer than 10 peers"}
    p0 = k.sum() / n.sum()
    s2 = p0 * (1 - p0) / n
    z = (k / n - p0) / np.sqrt(s2)
    if winsorise:
        lo, hi = np.quantile(z, [winsorise, 1 - winsorise])
        z = np.clip(z, lo, hi)
    phi = float((z ** 2).sum() / m)
    tau2 = 0.0
    if overdispersion == "additive" and m * phi > m - 1:
        w = 1 / s2
        tau2 = max(0.0, (m * phi - (m - 1)) / (w.sum() - (w ** 2).sum() / w.sum()))
    mult = phi if overdispersion == "multiplicative" and phi > 1 else 1.0

    def limits(nn, zz):
        se = math.sqrt(mult * p0 * (1 - p0) / nn + tau2)
        return max(0.0, p0 - zz * se), min(1.0, p0 + zz * se)

    y = target_k / target_n
    outer, inner = limits(target_n, outer_z), limits(target_n, inner_z)
    d = _direction(polarity)
    if d == 0:
        state = "within" if outer[0] <= y <= outer[1] else "watch"
    else:
        worse_outer = y > outer[1] if d > 0 else y < outer[0]
        worse_inner = y > inner[1] if d > 0 else y < inner[0]
        better_outer = y < outer[0] if d > 0 else y > outer[1]
        state = "adverse" if worse_outer else "watch" if worse_inner else "favourable" if better_outer else "within"
    return {
        "state": state, "value": y, "p0": p0, "phi": phi, "tau2": tau2, "mult": mult,
        "outer": outer, "inner": inner, "peers": m, "overdispersion": overdispersion,
        "outer_z": outer_z, "inner_z": inner_z,
    }


def funnel_rate(peers: pd.DataFrame, target_k: float, target_e: float, polarity: str,
                outer_z: float = 3.09, inner_z: float = 1.96, overdispersion: str = "additive",
                winsorise: float = 0.10, per: float = 100000) -> dict:
    """Funnel for event rates (Poisson counts over an exposure such as bed-days)."""
    peers = peers[(peers["denominator"] > 0)].dropna(subset=["numerator", "denominator"])
    k, e = peers["numerator"].to_numpy(float), peers["denominator"].to_numpy(float)
    m = len(e)
    if m < 10 or not target_e or pd.isna(target_e):
        return {"state": "unassessed", "reason": "fewer than 10 peers or no exposure"}
    r0 = k.sum() / e.sum()
    s2 = r0 / e
    z = (k / e - r0) / np.sqrt(s2)
    if winsorise:
        lo, hi = np.quantile(z, [winsorise, 1 - winsorise])
        z = np.clip(z, lo, hi)
    phi = float((z ** 2).sum() / m)
    tau2 = 0.0
    if overdispersion == "additive" and m * phi > m - 1:
        w = 1 / s2
        tau2 = max(0.0, (m * phi - (m - 1)) / (w.sum() - (w ** 2).sum() / w.sum()))
    mult = phi if overdispersion == "multiplicative" and phi > 1 else 1.0

    def limits(ee, zz):
        se = math.sqrt(mult * r0 / ee + tau2)
        return max(0.0, r0 - zz * se) * per, (r0 + zz * se) * per

    y = target_k / target_e * per
    outer, inner = limits(target_e, outer_z), limits(target_e, inner_z)
    d = _direction(polarity)
    worse_outer = y > outer[1] if d > 0 else y < outer[0]
    worse_inner = y > inner[1] if d > 0 else y < inner[0]
    better_outer = y < outer[0] if d > 0 else y > outer[1]
    state = "adverse" if worse_outer else "watch" if worse_inner else "favourable" if better_outer else "within"
    return {"state": state, "value": y, "p0": r0 * per, "phi": phi, "tau2": tau2, "mult": mult, "outer": outer,
            "inner": inner, "peers": m, "overdispersion": overdispersion, "outer_z": outer_z, "inner_z": inner_z,
            "kind": "rate", "per": per}


def funnel_curves(detail: dict, n_max: float, points: int = 120) -> pd.DataFrame:
    """Control-limit curves for charting a funnel result."""
    p0, tau2, mult = detail["p0"], detail["tau2"], detail["mult"]
    ns = np.linspace(max(50.0, n_max * 0.01), n_max, points)
    if detail.get("kind") == "rate":
        per = detail["per"]
        r0 = p0 / per
        se = np.sqrt(mult * r0 / ns + tau2)
        return pd.DataFrame({
            "n": ns,
            "outer_lo": np.clip(r0 - detail["outer_z"] * se, 0, None) * per, "outer_hi": (r0 + detail["outer_z"] * se) * per,
            "inner_lo": np.clip(r0 - detail["inner_z"] * se, 0, None) * per, "inner_hi": (r0 + detail["inner_z"] * se) * per,
        })
    se = np.sqrt(mult * p0 * (1 - p0) / ns + tau2)
    return pd.DataFrame({
        "n": ns,
        "outer_lo": np.clip(p0 - detail["outer_z"] * se, 0, 1), "outer_hi": np.clip(p0 + detail["outer_z"] * se, 0, 1),
        "inner_lo": np.clip(p0 - detail["inner_z"] * se, 0, 1), "inner_hi": np.clip(p0 + detail["inner_z"] * se, 0, 1),
    })


def published_band(band: str, mapping: dict) -> dict:
    state = mapping.get((band or "").strip())
    return {"state": state or "unassessed", "band": band}


def registry_limits(band: str, value: float | None, polarity: str, null_value: float = 1.0) -> dict:
    b = (band or "").lower()
    if "inside" in b:
        return {"state": "within", "band": band}
    if "outside" in b and value is not None and not math.isnan(value):
        d = _direction(polarity)
        worse = (value > null_value) if d > 0 else (value < null_value)
        return {"state": "adverse" if worse else "favourable", "band": band}
    return {"state": "unassessed", "band": band}


def comparator_gap(value: float | None, comparator: float | None, polarity: str, tolerance: float = 0.10) -> dict:
    if value is None or comparator is None or pd.isna(value) or pd.isna(comparator) or comparator == 0:
        return {"state": "unassessed"}
    d = _direction(polarity)
    if d == 0:
        return {"state": "unassessed"}
    rel = (value - comparator) / abs(comparator) * d  # positive = worse
    state = "watch" if rel > tolerance else "favourable" if rel < -tolerance else "within"
    return {"state": state, "relative_gap": rel, "tolerance": tolerance}


# --------------------------------------------------------------------------- local
# Special-cause rules follow NHS England "Making Data Count" (MDC):
#   1. a single point outside the 3-sigma process limits
#   2. a shift: a run of ``shift_run`` or more consecutive points on one side of the mean
#   3. a trend: a run of ``trend_run`` or more consecutive points all rising or all falling
#   4. two out of three consecutive points beyond 2 sigma on the same side
# Each flagged point is "concern" or "improvement" depending on the indicator's
# polarity. The overall variation state follows the latest point, as the MDC
# variation icons do. Run lengths are set in config/settings.yaml.


def special_cause(values, centre, sigma, polarity: str, shift_run: int = 7, trend_run: int = 7) -> dict:
    """Apply the four MDC rules. ``centre`` and ``sigma`` may vary point by point
    (as in a p′ chart). Returns per-point flags and labels."""
    v = np.asarray(values, float)
    c = np.broadcast_to(np.asarray(centre, float), v.shape)
    sd = np.broadcast_to(np.asarray(sigma, float), v.shape)
    n = len(v)
    z = np.where(sd > 0, (v - c) / np.where(sd > 0, sd, 1), 0.0)
    rules = {"outside": np.zeros(n, bool), "shift": np.zeros(n, bool), "trend": np.zeros(n, bool),
             "two_of_three": np.zeros(n, bool)}
    side = np.zeros(n, int)  # +1 above the mean, -1 below
    # 1. outside limits
    rules["outside"] = np.abs(z) > 3
    side = np.where(rules["outside"], np.sign(z), side).astype(int)
    # 2. shift
    sgn = np.sign(v - c)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and sgn[j + 1] == sgn[i] and sgn[i] != 0:
            j += 1
        if sgn[i] != 0 and j - i + 1 >= shift_run:
            rules["shift"][i:j + 1] = True
            side[i:j + 1] = np.where(side[i:j + 1] == 0, int(sgn[i]), side[i:j + 1])
        i = j + 1
    # 3. trend (ties break the run)
    d = np.sign(np.diff(v))
    i = 0
    while i < len(d):
        j = i
        while j + 1 < len(d) and d[j + 1] == d[i] and d[i] != 0:
            j += 1
        if d[i] != 0 and (j - i + 2) >= trend_run:
            rules["trend"][i:j + 2] = True
            side[i:j + 2] = np.where(side[i:j + 2] == 0, int(d[i]), side[i:j + 2])
        i = j + 1
    # 4. two of three beyond 2 sigma, same side
    for k in range(n - 2):
        for s_ in (1, -1):
            beyond = (z[k:k + 3] * s_) > 2
            if beyond.sum() >= 2:
                idx = np.arange(k, k + 3)[beyond]
                rules["two_of_three"][idx] = True
                side[idx] = np.where(side[idx] == 0, s_, side[idx])
    flagged = rules["outside"] | rules["shift"] | rules["trend"] | rules["two_of_three"]
    dirn = _direction(polarity)
    labels = []
    for f, s_ in zip(flagged, side):
        if not f or s_ == 0:
            labels.append("common")
        elif dirn == 0:
            labels.append("special")
        else:
            labels.append("concern" if s_ * dirn > 0 else "improvement")
    return {"rules": {k: r.tolist() for k, r in rules.items()}, "labels": labels}


def _summarise(values, centre, sigma, polarity, shift_run, trend_run, min_robust=15) -> dict:
    sc = special_cause(values, centre, sigma, polarity, shift_run, trend_run)
    last = sc["labels"][-1]
    state = {"concern": "deteriorating", "improvement": "improving"}.get(last, "stable")
    if last != "common":
        names = {"outside": "point outside the limits", "shift": f"shift ({shift_run}+ points one side of the mean)",
                 "trend": f"trend ({trend_run}+ points rising or falling)", "two_of_three": "two of three points beyond 2σ"}
        fired = [names[name] for name, flags in sc["rules"].items() if flags[-1]]
        reason = "latest point flagged by: " + ", ".join(fired)
    else:
        reason = "common cause variation at the latest point"
    if len(values) < min_robust:
        reason += f" (only {len(values)} points; MDC suggests 15 or more for robust limits)"
    return {"state": state, "reason": reason, "point_labels": sc["labels"], "rules": sc["rules"]}


def assurance(target, lower: float, upper: float, polarity: str) -> str:
    """MDC assurance icon: can the process be expected to meet the target?"""
    if target is None or pd.isna(target) or _direction(polarity) == 0:
        return "no target"
    if lower <= target <= upper:
        return "hit and miss"
    passing = target < lower if polarity == "higher_is_better" else target > upper
    return "consistently passing" if passing else "consistently failing"


def laney_p(k, n, polarity: str, baseline_points: int = 24, min_points: int = 12, shift_run: int = 7,
            trend_run: int = 7, target=None) -> dict:
    """Laney p′ chart (Laney 2002) with MDC special-cause rules. The baseline is the
    first ``baseline_points`` points when the series is longer, otherwise all points."""
    k, n = np.asarray(k, float), np.asarray(n, float)
    if len(n) < min_points:
        return {"state": "unassessed", "reason": f"fewer than {min_points} points"}
    b = baseline_points if len(n) > baseline_points else len(n)
    pbar = k[:b].sum() / n[:b].sum()
    p = k / n
    with np.errstate(divide="ignore", invalid="ignore"):  # months with no activity give NaN, skipped
        z = (p[:b] - pbar) / np.sqrt(pbar * (1 - pbar) / n[:b])
    sigma_z = float(np.nanmean(np.abs(np.diff(z))) / 1.128)
    se = sigma_z * np.sqrt(pbar * (1 - pbar) / n)
    lower, upper = np.clip(pbar - 3 * se, 0, 1), np.clip(pbar + 3 * se, 0, 1)
    out = _summarise(p, pbar, se, polarity, shift_run, trend_run)
    out.update(centre=pbar, sigma_z=sigma_z, baseline_points=b, values=p.tolist(), lower=lower.tolist(),
               upper=upper.tolist(), assurance=assurance(target, lower[-1], upper[-1], polarity))
    return out


def xmr(values, polarity: str, min_points: int = 12, shift_run: int = 7, trend_run: int = 7,
        baseline_points: int | None = None, screen_outliers: bool = True, target=None) -> dict:
    """Individuals (XmR) chart, as used by Making Data Count. Moving ranges above
    3.267 × the mean moving range are screened out before setting limits."""
    v = np.asarray(values, float)
    if len(v) < min_points:
        return {"state": "unassessed", "reason": f"fewer than {min_points} points"}
    b = baseline_points if baseline_points and len(v) > baseline_points else len(v)
    base = v[:b]
    centre = float(base.mean())
    mr = np.abs(np.diff(base))
    mr_bar = float(mr.mean())
    if screen_outliers and len(mr):
        kept = mr[mr <= 3.267 * mr_bar]
        mr_bar = float(kept.mean()) if len(kept) else mr_bar
    sigma = mr_bar / 1.128
    lower, upper = np.full_like(v, centre - 3 * sigma), np.full_like(v, centre + 3 * sigma)
    out = _summarise(v, centre, sigma, polarity, shift_run, trend_run)
    out.update(centre=centre, sigma=sigma, baseline_points=b, values=v.tolist(), lower=lower.tolist(),
               upper=upper.tolist(), assurance=assurance(target, lower[-1], upper[-1], polarity))
    return out
