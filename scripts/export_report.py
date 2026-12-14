"""Write the dashboard as one self-contained, interactive HTML file.

    python scripts/export_report.py [output.html] [--settings settings.foundry.yaml] [--no-missing]

The file needs no server or internet connection: send it as an attachment or put
it on a shared drive. In Foundry, run it in a terminal or notebook in the workspace
(with --settings settings.foundry.yaml) and the file appears beside the code.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", nargs="?", default="quality-horizon-report.html")
    ap.add_argument("--settings", help="settings overlay in config/, e.g. settings.foundry.yaml")
    ap.add_argument("--no-missing", action="store_true", help="leave catalogue measures with no data out of the matrix")
    ap.add_argument("--title", help="report title (default: the title in settings)")
    a = ap.parse_args(argv)
    if a.settings:
        os.environ["QH_SETTINGS"] = a.settings
    from qhorizon import pipeline, report
    results = pipeline.run()
    for w in results.warnings:
        print("Warning:", w)
    path = report.write(results, a.out, title=a.title, include_missing=not a.no_missing)
    print(f"Wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
