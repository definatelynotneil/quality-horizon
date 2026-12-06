"""Extract every source in a folder of raw downloads into data/tidy/.

Usage: python scripts/extract_all.py PATH/TO/DOWNLOADS [source ...]
With no source names, every extractor runs.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qhorizon.extract.sources import EXTRACTORS  # noqa: E402

if __name__ == "__main__":
    folder = Path(sys.argv[1])
    names = sys.argv[2:] or list(EXTRACTORS)
    out_dir = ROOT / "data" / "tidy"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        df = EXTRACTORS[name](folder)
        df.to_csv(out_dir / f"{name}.csv.gz", index=False)
        periods = f"{df['period_end'].min():%b %Y} – {df['period_end'].max():%b %Y}" if len(df) else "none"
        print(f"{name:14s} {len(df):7d} rows  {df['org_code'].nunique():4d} orgs  "
              f"{df['indicator_id'].nunique()} indicators  {periods}")
