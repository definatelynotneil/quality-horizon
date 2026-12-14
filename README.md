# Quality horizon

A horizon scanning dashboard for system-level quality data. It pulls many quality
indicators into one overview, organised by organisation and by quality domain
(Safety, Effectiveness, Experience) × Donabedian type (Structure, Process, Outcome),
so that struggling services stand out and gaps in what we know are visible.

The first version covers the trusts in the Herefordshire & Worcestershire and
Coventry & Warwickshire ICBs, but nothing area-specific is in the code: it all
lives in `config/`.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Tests: `pip install pytest && pytest`.

## How it fits together

```
config/
  settings.yaml        area name, adapters to run, signal thresholds, colours
  organisations.csv    organisations in scope (ODS code, sector, ICB, name aliases)
  catalogue.csv        the measures we would like to see (166), grouped into families A–Q;
                       refresh from the shared catalogue with scripts/sync_catalogue.py
  indicators.yaml      indicators we actually have data for, each linked to a catalogue measure
qhorizon/
  adapters/            one module per data source -> common observation table
  signals/methods.py   funnel plots, Making Data Count SPC rules, published bands
  signals/engine.py    one status per organisation × indicator, plus "missing" rows
  summary.py           grid counts and the family headline
  charts.py            Plotly charts for the detail view
data/raw/              source extracts committed to the repo
docs/method.md         plain-English method (also shown in the app)
streamlit_app.py       the dashboard
```

Every result ends up with one status: **adverse**, **watch**, **OK**, **unassessed**
or **missing**, plus an **out of date** flag. See `docs/method.md` for the rules.

## Foundry test deployment

A slim variant runs inside a Palantir Foundry Code Workspace:

- `foundry_app.py` is the Streamlit entry file to publish. It layers
  `config/settings.foundry.yaml` over `config/settings.yaml` (via `QH_SETTINGS`), so only
  the `foundry` adapter runs and the Signal breadth tab is off.
- `qhorizon/adapters/foundry.py` takes the `pyarrow.Table` Foundry returns and renames its
  columns using `config/foundry.yaml`. In a notebook, `foundry.check(query)` shows what maps.
- `requirements-foundry.txt` lists the conda packages it needs (no scipy or openpyxl).
- `python scripts/make_foundry_bundle.py` writes `foundry-bundle.zip` with just these files,
  for uploading through JupyterLab.
- `python scripts/export_report.py report.html [--settings settings.foundry.yaml]` writes the
  dashboard as one self-contained interactive HTML file (matrix, filters, click-to-open charts)
  that opens offline in any browser, for handing to colleagues.
- Never commit Foundry data: `data/foundry/` is git-ignored.

## Adding a dataset

1. Add a module in `qhorizon/adapters/` with a loader decorated `@register("name")`
   that returns `{"observations": DataFrame}` in the format in `qhorizon/schema.py`
   (add `"peers"` with every provider's numerator and denominator to get funnel plots).
2. Add `name` to `adapters` in `config/settings.yaml`.
3. Add its indicators to `config/indicators.yaml`, with `catalogue_id` pointing at
   the matching measure in `config/catalogue.csv`.

## Using it for another area

Edit `config/organisations.csv` and `config/settings.yaml`. Adapters that read
national files (such as ECDS) pick up the new organisations automatically.

## Data sources so far

| Source | Adapter | Notes |
|---|---|---|
| NHS England ECDS 12-hour performance, Jul 2024 – Oct 2026 | `ecds_12hr` | All England providers; rebuilt from the workbooks with `scripts/extract_ecds.py`. October 2026 is provisional. |
| NHS England data gateway, CQC surveys, CQC assessment, National Joint Registry | `prototype_snapshot` | Hand-collected for the December 2026 HTML prototype; to be replaced by automated adapters. |

## Deploying to Streamlit Community Cloud

1. Sign in at https://share.streamlit.io with GitHub.
2. Create app → this repository → branch `main` → main file `streamlit_app.py`.
3. Private repositories are supported; the app itself can be public or restricted to invited viewers.
