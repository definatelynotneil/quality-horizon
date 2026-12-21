"""Signal history: what the dashboard would have shown at each past month end.

For each month end M, observations and peers are cut to periods ending on or before M and
scored again with the same engine, so a month's statuses use only data whose period had
ended by then. Publication lags are not known, so this is slightly optimistic: a result
counts from the end of its period, not from the day it was published.

A result is "updated" in a month if its latest period changed since the previous month end
(or it appeared for the first time); otherwise it is "unchanged" (carried forward).

Building 24 months takes about 40 seconds, so ``scripts/build_signal_history.py`` saves the
result to ``data/derived/history/``. The app uses the saved file when its fingerprint matches
the data loaded, and rebuilds it otherwise.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
from pathlib import Path

import pandas as pd

from qhorizon.pipeline import add_unit
from qhorizon.signals import engine

KEEP = ["org_code", "org", "icb", "service_unit", "site", "indicator_id", "name", "domain", "type", "service", "status",
        "national_state", "local_state", "period_end", "period_label", "value", "unit", "stale"]
DATA_STATUSES = ["adverse", "watch", "unassessed", "ok"]


def fingerprint(observations: pd.DataFrame, settings: dict | None = None) -> dict:
    """Identifies the data and signal settings a saved history was built from."""
    rules = json.dumps({k: (settings or {}).get(k) for k in ("signals", "published_bands")}, sort_keys=True,
                       default=str)
    return {"version": 2, "rows": int(len(observations)), "latest": str(pd.to_datetime(observations["period_end"]).max().date()),
            "indicators": int(observations["indicator_id"].nunique()),
            "rules": hashlib.sha1(rules.encode()).hexdigest()[:12]}


def month_ends(observations: pd.DataFrame, months: int) -> list[pd.Timestamp]:
    last = pd.to_datetime(observations["period_end"]).max() + pd.offsets.MonthEnd(0)
    return list(pd.date_range(end=last, periods=months, freq="ME"))


def build(ctx, observations: pd.DataFrame, peers: pd.DataFrame, months: int = 24, progress=None) -> pd.DataFrame:
    frames = []
    # One extra month before the window, so the first month shown can tell updated from unchanged.
    ends = month_ends(observations, months + 1)
    for i, m in enumerate(ends):
        o = observations[observations["period_end"] <= m]
        p = peers[peers["period_end"] <= m]
        s = add_unit(engine.score(dataclasses.replace(ctx, as_of=m), o, p))
        s = s[s["status"].isin(DATA_STATUSES)][KEEP].assign(month=m)
        frames.append(s)
        if progress:
            progress((i + 1) / len(ends))
    h = mark_updates(pd.concat(frames, ignore_index=True))
    return h[h["month"] > ends[0]].reset_index(drop=True)


def mark_updates(h: pd.DataFrame) -> pd.DataFrame:
    key = ["org_code", "site", "indicator_id"]
    h = h.sort_values(key + ["month"]).reset_index(drop=True)
    prev = h.groupby(key)["period_end"].shift()
    prev_status = h.groupby(key)["status"].shift()
    h["updated"] = prev.isna() | (h["period_end"] != prev)
    h["prev_status"] = prev_status.fillna("")
    return h


def save(h: pd.DataFrame, folder: Path, fp: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    h.to_csv(folder / "signal_history.csv.gz", index=False)
    (folder / "meta.json").write_text(json.dumps(fp | {"months": int(h["month"].nunique())}, indent=1))


def load(folder: Path, fp: dict, months: int) -> pd.DataFrame | None:
    """The saved history, or None if missing or built from different data."""
    meta = folder / "meta.json"
    if not meta.exists():
        return None
    m = json.loads(meta.read_text())
    if {k: m.get(k) for k in fp} != fp or m.get("months", 0) < months:
        return None
    h = pd.read_csv(folder / "signal_history.csv.gz", parse_dates=["month", "period_end"],
                    keep_default_na=False, na_values=[""])
    h["site"] = h["site"].fillna("")
    if "service_unit" not in h:
        h = add_unit(h)
    h["prev_status"] = h["prev_status"].fillna("")
    for c in ("updated", "stale"):
        h[c] = h[c].astype(str).str.lower().eq("true")
    return h


def monthly_counts(h: pd.DataFrame, by: str = "service_unit") -> pd.DataFrame:
    """Per ``by`` value and month: counts by status split into updated and unchanged."""
    g = h.assign(n=1, kind=h["status"] + "_" + h["updated"].map({True: "updated", False: "unchanged"}))
    out = g.pivot_table(index=[by, "month"], columns="kind", values="n", aggfunc="sum", fill_value=0)
    cols = [f"{s}_{u}" for s in DATA_STATUSES for u in ("updated", "unchanged")]
    out = out.reindex(columns=cols, fill_value=0)
    # Every group gets every month, so charts share one time axis.
    full = pd.MultiIndex.from_product([sorted(h[by].dropna().unique()), sorted(h["month"].unique())],
                                      names=[by, "month"])
    out = out.reindex(full, fill_value=0)
    for s in DATA_STATUSES:
        out[s] = out[f"{s}_updated"] + out[f"{s}_unchanged"]
    out["results"] = out[DATA_STATUSES].sum(axis=1)
    out["updated"] = out[[f"{s}_updated" for s in DATA_STATUSES]].sum(axis=1)
    return out.reset_index()


def transitions(h: pd.DataFrame, month: pd.Timestamp) -> dict:
    """How the signals at ``month`` compare with the month before."""
    x = h[h["month"] == month]
    sig = {"adverse", "watch"}
    return {
        "new": int((x["status"].isin(sig) & ~x["prev_status"].isin(sig)).sum()),
        "continuing": int((x["status"].isin(sig) & x["prev_status"].isin(sig)).sum()),
        "resolved": int((~x["status"].isin(sig) & x["prev_status"].isin(sig)).sum()),
    }


SORTS = {"org_adverse": "Trust, then most adverse now", "adverse_now": "Most adverse now", "signals_now": "Most adverse + watch now",
         "rise": "Biggest rise over the last 3 months", "name": "Name A–Z"}


def order(counts: pd.DataFrame, how: str, by: str = "service_unit") -> list:
    last = counts["month"].max()
    now = counts[counts["month"] == last].set_index(by)
    names = sorted(counts[by].unique())
    if how == "name":
        return names
    if how == "org_adverse":
        adv = now["adverse"].reindex(names).fillna(0)
        wat = now["watch"].reindex(names).fillna(0)
        trust = (lambda n: n.partition(" · ")[0]) if by == "service_unit" else (lambda n: n)
        return sorted(names, key=lambda n: (trust(n), -adv[n], -wat[n], n))
    if how == "rise":
        back = counts[counts["month"] == sorted(counts["month"].unique())[-4]].set_index(by) \
            if counts["month"].nunique() >= 4 else now
        sig = lambda d: (d["adverse"] + d["watch"]).reindex(names).fillna(0)
        score = sig(now) - sig(back)
        return sorted(names, key=lambda n: (-score[n], n))
    col = now["adverse"] if how == "adverse_now" else now["adverse"] + now["watch"]
    col = col.reindex(names).fillna(0)
    return sorted(names, key=lambda n: (-col[n], -float(now["watch"].get(n, 0)) if n in now.index else 0, n))
