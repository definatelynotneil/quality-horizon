"""Rebuild what the dashboard would have shown at each past month end and save it for the
Signal trends tab. Re-run after loading new data (the app rebuilds it itself if the saved
copy is out of date, which takes about 40 seconds).

    python scripts/build_signal_history.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qhorizon import config, history, pipeline  # noqa: E402


def main() -> None:
    r = pipeline.run(config.load())
    hc = r.ctx.settings.get("history", {})
    months = int(hc.get("months", 24))
    h = history.build(r.ctx, r.observations, r.peers, months,
                      progress=lambda f: print(f"\r{f:.0%}", end="", flush=True))
    folder = r.ctx.root / hc.get("dir", "data/derived/history")
    history.save(h, folder, history.fingerprint(r.observations, r.ctx.settings))
    print(f"\nSaved {len(h):,} rows for {h['month'].nunique()} months to {folder}")


if __name__ == "__main__":
    main()
