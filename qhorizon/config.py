"""Load and validate everything under config/."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]

INDICATOR_FIELDS = {
    "id": None,
    "name": None,
    "set": None,                 # family of indicators published together (e.g. one survey)
    "domain": None,              # Safety | Effectiveness | Experience | Context
    "type": None,                # Structure | Process | Outcome | Context
    "service": "Trust-wide",
    "unit": "proportion",        # proportion | rate (per 100,000) | score | ratio | count | number
    "polarity": "neutral",       # higher_is_better | lower_is_better | neutral
    "frequency": "monthly",
    "stale_after_days": 120,
    "national_method": "none",   # funnel_proportion | published_band | registry_limits | comparator_gap | none
    "local_method": "none",      # laney_p | xmr | none
    "catalogue_id": "",          # measure in config/catalogue.csv this indicator evidences
    "gap_tolerance": None,
    "target": None,
    "national_window": 1,        # periods pooled for the national comparison (e.g. 12 for rare events)              # optional standard, used for the MDC assurance judgement
    "source": "",
    "description": "",
}
NATIONAL_METHODS = {"funnel_proportion", "funnel_rate", "published_band", "registry_limits", "comparator_gap", "none"}
LOCAL_METHODS = {"laney_p", "xmr", "none"}
POLARITIES = {"higher_is_better", "lower_is_better", "neutral"}


@dataclass
class Context:
    root: Path
    settings: dict
    organisations: pd.DataFrame
    indicators: pd.DataFrame
    catalogue: pd.DataFrame
    as_of: pd.Timestamp
    data_dir: Path = field(init=False)

    def __post_init__(self):
        self.data_dir = self.root / "data"

    @property
    def org_codes(self) -> list[str]:
        return self.organisations["org_code"].tolist()

    def org_alias_map(self) -> dict[str, str]:
        """Map every known name or alias to an ODS code."""
        out = {}
        for _, r in self.organisations.iterrows():
            out[r["org_code"]] = r["org_code"]
            out[r["name"]] = r["org_code"]
            out[r["short_name"]] = r["org_code"]
            for a in str(r.get("aliases") or "").split("|"):
                if a.strip():
                    out[a.strip()] = r["org_code"]
        return out


def load_indicators(path: Path) -> pd.DataFrame:
    raw = yaml.safe_load(path.read_text()) or []
    rows, ids = [], set()
    for item in raw:
        rec = {k: item.get(k, default) for k, default in INDICATOR_FIELDS.items()}
        unknown = set(item) - set(INDICATOR_FIELDS)
        if unknown:
            raise ValueError(f"{rec['id']}: unknown fields {sorted(unknown)}")
        if not rec["id"] or rec["id"] in ids:
            raise ValueError(f"Indicator id missing or duplicated: {rec['id']!r}")
        if rec["national_method"] not in NATIONAL_METHODS:
            raise ValueError(f"{rec['id']}: national_method {rec['national_method']!r}")
        if rec["local_method"] not in LOCAL_METHODS:
            raise ValueError(f"{rec['id']}: local_method {rec['local_method']!r}")
        if rec["polarity"] not in POLARITIES:
            raise ValueError(f"{rec['id']}: polarity {rec['polarity']!r}")
        rec["set"] = rec["set"] or rec["id"]
        ids.add(rec["id"])
        rows.append(rec)
    return pd.DataFrame(rows, columns=list(INDICATOR_FIELDS))


def load(root: Path | None = None, as_of: str | None = None) -> Context:
    root = Path(root or ROOT)
    settings = yaml.safe_load((root / "config" / "settings.yaml").read_text())
    # QH_SETTINGS names a second file whose top-level keys replace those in settings.yaml
    # (e.g. settings.foundry.yaml for the Foundry deployment).
    overlay = os.environ.get("QH_SETTINGS", "").strip()
    if overlay and overlay != "settings.yaml":
        settings.update(yaml.safe_load((root / "config" / overlay).read_text()) or {})
    orgs = pd.read_csv(root / "config" / "organisations.csv", dtype=str).fillna("")
    indicators = load_indicators(root / "config" / "indicators.yaml")
    catalogue = pd.read_csv(root / "config" / "catalogue.csv", dtype=str).fillna("")
    unknown = set(indicators["catalogue_id"]) - set(catalogue["id"]) - {""}
    if unknown:
        raise ValueError(f"indicators.yaml refers to catalogue ids not in catalogue.csv: {sorted(unknown)}")
    stamp = as_of or str(settings.get("as_of", "today"))
    as_of_ts = pd.Timestamp(date.today()) if stamp == "today" else pd.Timestamp(stamp)
    return Context(root=root, settings=settings, organisations=orgs, indicators=indicators,
                   catalogue=catalogue, as_of=as_of_ts)
