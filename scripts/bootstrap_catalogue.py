"""One-off: draft config/indicators.yaml from the prototype snapshot.

Kept for transparency about where the first catalogue came from. After the
first run, edit config/indicators.yaml by hand; re-running overwrites it.
"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qhorizon.adapters.prototype_snapshot import SUPERSEDED, indicator_id  # noqa: E402

LOWER_IS_BETTER = {"nhse_elective_proportion_waiting_over_52_weeks",
                   "nhse_diagnostics_proportion_waiting_over_6_weeks"}
SERVICE = {
    "nhse_a_e_4_hour_performance": "Emergency care",
    "NHS England public data gateway": "Planned care",
    "CQC urgent and emergency care survey": "Emergency care",
    "CQC service assessment": "Emergency care",
    "CQC community mental health survey": "Community mental health",
    "National Joint Registry": "Orthopaedics",
}
# Link each indicator to a measure in config/catalogue.csv
CATALOGUE = {
    "nhse_a_e_4_hour_performance": "A01",
    "nhse_elective_proportion_waiting_within_18_weeks": "B01",
    "nhse_elective_proportion_waiting_over_52_weeks": "B02",
    "nhse_cancer_faster_diagnosis": "B03",
    "nhse_cancer_62_day_combined": "B04",
    "nhse_cancer_31_day_treatment_standard": "B05",
    "nhse_diagnostics_proportion_waiting_over_6_weeks": "B06",
    "CQC urgent and emergency care survey": "I03",
    "CQC community mental health survey": "I04",
    "CQC service assessment": "O04",
}


def catalogue_id(iid, rec):
    if iid in CATALOGUE:
        return CATALOGUE[iid]
    if rec["source"] in CATALOGUE:
        return CATALOGUE[rec["source"]]
    if rec["domain"] == "Context":
        return "Q03"
    if "mortality" in rec["name"]:
        return "C09"
    if "Revision ratio" in rec["name"]:
        return "N02"
    return "L03"  # NJR consent rate ~ registry case ascertainment


SET = {
    "NHS England public data gateway": "nhse_gateway",
    "CQC urgent and emergency care survey": "cqc_uec_survey",
    "CQC community mental health survey": "cqc_cmh_survey",
    "CQC service assessment": "cqc_ed_assessment",
}


def entry(rec):
    iid = indicator_id(rec)
    src = rec["source"]
    val = str(rec["value"])
    unit = "proportion" if val.endswith("%") else "score" if "/10" in val else "ratio" if "ratio" in rec["name"] else "number"
    e = {"id": iid, "name": rec["name"], "set": SET.get(src, "njr_" + ("activity" if rec["domain"] == "Context" else "outcomes")),
         "catalogue_id": catalogue_id(iid, rec), "domain": rec["domain"], "type": rec["type"], "service": SERVICE.get(iid, SERVICE[src]), "unit": unit}
    if src == "NHS England public data gateway":
        e["domain"] = "Safety"  # waiting times are treated as safety (Neil, Dec 2026)
        e.update(polarity="lower_is_better" if iid in LOWER_IS_BETTER else "higher_is_better",
                 frequency="monthly", stale_after_days=120, national_method="comparator_gap",
                 local_method="xmr")
    elif src.startswith("CQC") and "survey" in src:
        e.update(polarity="higher_is_better", frequency="survey", stale_after_days=900,
                 national_method="published_band", local_method="none")
    elif src == "CQC service assessment":
        e.update(polarity="neutral", frequency="ad hoc", stale_after_days=730,
                 national_method="none", local_method="none")
    elif rec["domain"] == "Context":
        e.update(polarity="neutral", frequency="annual", stale_after_days=550,
                 national_method="none", local_method="none")
    elif "ratio" in rec["name"]:
        e.update(polarity="lower_is_better", frequency="annual", stale_after_days=550,
                 national_method="registry_limits", local_method="none")
    else:  # NJR consent rate
        e.update(polarity="higher_is_better", frequency="annual", stale_after_days=550,
                 national_method="none", local_method="none")
    e.update(source=src, description=rec.get("description", "") or "")
    return e


records = json.loads((ROOT / "data/raw/prototype_snapshot.json").read_text())
out = {}
for r in records:
    iid = indicator_id(r)
    if iid not in SUPERSEDED and iid not in out:
        out[iid] = entry(r)

ecds = {
    "id": "ae_12hr_wait", "name": "A&E 12-hour waits from arrival (Type 1 and 2)", "set": "ecds_12hr", "catalogue_id": "A02",
    "domain": "Safety", "type": "Process", "service": "Emergency care", "unit": "proportion",
    "polarity": "lower_is_better", "frequency": "monthly", "stale_after_days": 120,
    "national_method": "funnel_proportion", "local_method": "laney_p",
    "source": "NHS England ECDS 12-hour performance",
    "description": "Share of Type 1 and 2 A&E attendances spending over 12 hours from arrival to departure. "
                   "Counts are rounded to the nearest 5 by NHS England.",
}
items = [ecds] + list(out.values())
header = ("# Indicators with data. One entry per indicator; see README for field meanings.\n"
          "# catalogue_id links each one to a measure in config/catalogue.csv.\n"
          "# Drafted by scripts/bootstrap_catalogue.py from the prototype, then edited by hand.\n")
(ROOT / "config/indicators.yaml").write_text(header + yaml.safe_dump(items, sort_keys=False, allow_unicode=True, width=110))
print(len(items), "indicators")
