"""Zip the files the Foundry test deployment needs, for upload through JupyterLab.

    python scripts/make_foundry_bundle.py [output.zip]

Leaves out data, analysis, tests and the Signal breadth code's prebuilt maps.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["foundry_app.py", "streamlit_app.py", "requirements-foundry.txt", "README.md", "docs/method.md",
         "scripts/export_report.py"]
FOLDERS = ["qhorizon", "config"]


def main(out: str = "foundry-bundle.zip") -> None:
    out_path = Path(out).resolve()
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(ROOT / f, f)
        for folder in FOLDERS:
            for p in sorted((ROOT / folder).rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts:
                    z.write(p, p.relative_to(ROOT).as_posix())
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main(*sys.argv[1:])
