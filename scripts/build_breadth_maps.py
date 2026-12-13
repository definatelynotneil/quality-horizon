"""Learn the signal-breadth maps from national data in data/tidy and save them
to the folder named in settings.yaml (breadth.maps_dir). Re-run when new data
is extracted. Usage: python scripts/build_breadth_maps.py"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qhorizon import breadth, config  # noqa: E402

ctx = config.load()
tidy = pd.concat([pd.read_csv(f) for f in (ctx.root / "data/tidy").glob("*.csv.gz")], ignore_index=True)
built = breadth.build(tidy, ctx.indicators, ctx.settings)
cfg = ctx.settings["breadth"]
checks = {}
for mode in breadth.MODES:
    for dom in ("cqc_well_led", "cqc_safe"):
        checks[f"{mode}:{dom}"] = breadth.cqc_check(built, tidy, mode, cfg["level_states"], cfg["story_cut"], dom)
built["meta"]["cqc_check"] = checks
out = ctx.root / cfg["maps_dir"]
breadth.save(built, out)
print(f"Saved maps to {out}")
for k, v in built["meta"]["effective_number"].items():
    print(f"  {k}: effective number {v:.1f}")
for k, v in checks.items():
    print(f"  CQC {k}: n={v['trusts']}, rho k={v['k']:.2f} eff={v['effective_n']:.2f} stories={v['stories']:.2f}")
