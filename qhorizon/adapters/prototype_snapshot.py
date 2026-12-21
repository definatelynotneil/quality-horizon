"""Records hand-collected for the December 2026 HTML prototype.

The prototype held 217 results from five public sources (NHS England data
gateway, CQC urgent and emergency care survey, CQC community mental health
survey, a CQC service assessment and the National Joint Registry). They are
kept as ``data/raw/prototype_snapshot.json`` so nothing is lost while each
source gets its own automated adapter. When a source gains a proper adapter,
add its prefix to ``SUPERSEDED`` so the two don't double count.
"""
from __future__ import annotations

import json
import re

import pandas as pd

from qhorizon.adapters import register
from qhorizon.schema import empty_observations

SOURCE_PREFIX = {
    "NHS England public data gateway": "nhse",
    "CQC urgent and emergency care survey": "cqc_uec",
    "CQC community mental health survey": "cqc_cmh",
    "CQC service assessment": "cqc_ed_assess",
    "National Joint Registry": "njr",
}
# Records whose indicator now comes from a dedicated adapter.
SUPERSEDED = {  # -> ecds_12hr and the tidy public extracts
    "nhse_a_e_12_hour_performance", "nhse_a_e_4_hour_performance",
    "nhse_elective_proportion_waiting_within_18_weeks", "nhse_elective_proportion_waiting_over_52_weeks",
    "nhse_cancer_faster_diagnosis", "nhse_cancer_31_day_treatment_standard", "nhse_cancer_62_day_combined",
    "nhse_diagnostics_proportion_waiting_over_6_weeks",
}

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower().replace("&", " and ").replace("·", " ")).strip("_")


def _window_years(period: str) -> str:
    years = re.findall(r"(\d{4})", period)
    if len(years) == 2:
        return f"{int(years[1]) - int(years[0])}y"
    return ""


def indicator_id(rec: dict) -> str:
    base = f"{SOURCE_PREFIX[rec['source']]}_{slug(rec['name'])}"
    base = base.replace("a_and_e", "a_e")
    win = _window_years(rec["period"]) if rec["source"] == "National Joint Registry" else ""
    return f"{base}_{win}" if win else base


def parse_value(text) -> tuple[float | None, str]:
    s = str(text).strip()
    if re.fullmatch(r"[Ff]ewer [Tt]han \d+", s):
        return None, s
    m = re.fullmatch(r"([\d.,]+)\s*%", s)
    if m:
        return float(m.group(1).replace(",", "")) / 100, ""
    m = re.fullmatch(r"([\d.]+)\s*/\s*10", s)
    if m:
        return float(m.group(1)), ""
    try:
        return float(s.replace(",", "")), ""
    except ValueError:
        return None, s


def _month(label: str) -> pd.Period:
    """'Oct 25' or 'Sep 2026' -> monthly period."""
    mon, yr = label.split()
    yr = int(yr) + (2000 if len(yr) == 2 else 0)
    return pd.Period(year=yr, month=MONTHS[mon[:3].lower()], freq="M")


def parse_period(text: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    t = text.strip()
    m = re.fullmatch(r"(\d{1,2}) (\w+) (\d{4}) - (\d{1,2}) (\w+) (\d{4})", t)
    if m:
        return pd.Timestamp(" ".join(m.groups()[:3])), pd.Timestamp(" ".join(m.groups()[3:]))
    m = re.fullmatch(r"(\w{3}) (\d{4}) - (\w{3}) (\d{4})", t)
    if m:
        a, b = _month(f"{m[1]} {m[2]}"), _month(f"{m[3]} {m[4]}")
        return a.start_time, b.end_time.normalize()
    m = re.match(r"(\w{3}) (\d{4})", t)
    if m and m[1].lower() in MONTHS:
        p = _month(f"{m[1]} {m[2]}")
        return p.start_time, p.end_time.normalize()
    m = re.match(r"(\d{4})", t)
    if m:
        y = int(m[1])
        return pd.Timestamp(y, 1, 1), pd.Timestamp(y, 12, 31)
    raise ValueError(f"Unrecognised period {text!r}")


def parse_comparison(text: str, unit_is_pct: bool) -> tuple[float | None, str, str]:
    """Return (comparator value, comparator label, published band)."""
    s = (text or "").strip()
    m = re.fullmatch(r"(England|National mean)\s+([\d.,]+)(%?)", s)
    if m:
        v = float(m[2].replace(",", ""))
        return (v / 100 if m[3] else v), m[1], ""
    if re.search(r"expected|About the same|control limits", s):
        return None, "", s
    return None, s, ""


@register("prototype_snapshot")
def load(ctx) -> dict:
    path = ctx.data_dir / "raw" / "prototype_snapshot.json"
    if not path.exists():
        return {"observations": empty_observations()}
    records = json.loads(path.read_text())
    aliases = ctx.org_alias_map()
    rows = []
    for rec in records:
        iid = indicator_id(rec)
        if iid in SUPERSEDED:
            continue
        org = aliases.get(rec["trust"])
        if org is None:
            continue
        site = rec["scope"] if rec["source"] in ("National Joint Registry", "CQC service assessment") else ""
        value, note = parse_value(rec["value"])
        pct = str(rec["value"]).strip().endswith("%")
        comp, comp_label, band = parse_comparison(rec.get("comparison", ""), pct)
        common = dict(org_code=org, site=site, indicator_id=iid, source=rec["source"],
                      source_url=rec.get("url", ""), published_band=band, provisional=False)
        if rec.get("rows"):
            # monthly history: [label, local %, England %]
            for label, local, england in rec["rows"]:
                p = _month(label)
                rows.append({**common, "period_start": p.start_time, "period_end": p.end_time.normalize(),
                             "period_label": p.strftime("%b %Y"), "value": float(local) / 100,
                             "comparator_value": float(england) / 100, "comparator_label": "England",
                             "note": ""})
        else:
            start, end = parse_period(rec["period"])
            # NJR rows carry the national ratio and the record count only in the description.
            desc = rec.get("description", "") or ""
            m = re.search(r"National ratio\s+(\d+(?:\.\d+)?)", desc)
            if comp is None and m:
                comp, comp_label = float(m[1]), "National"
            m = re.search(r"Records analysed:\s*([\d,]+)", desc)
            if m:
                common = {**common, "denominator": float(m[1].replace(",", ""))}
            rows.append({**common, "period_start": start, "period_end": end, "period_label": rec["period"],
                         "value": value, "comparator_value": comp, "comparator_label": comp_label,
                         "note": note or rec.get("description", "")})
    return {"observations": pd.DataFrame(rows)}
