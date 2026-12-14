import pandas as pd
import pyarrow as pa
import pytest

from qhorizon import config
from qhorizon.adapters import foundry


@pytest.fixture(scope="module")
def ctx():
    return config.load()


def _mapping(**over):
    m = {"layout": "long", "value_scale": 1, "columns": {
        "org_code": "ORG", "indicator_id": "METRIC", "period_end": "MONTH",
        "numerator": "NUM", "denominator": "DEN"}}
    m.update(over)
    return m


def _table():
    return pa.table({
        "ORG": ["RWP", "RWP", "Wye Valley", "XYZ"],
        "METRIC": ["AE12", "AE12", "AE12", "AE12"],
        "MONTH": pd.to_datetime(["2026-09-30", "2026-10-31", "2026-10-31", "2026-10-31"]),
        "NUM": [10.0, 12.0, 5.0, 40.0], "DEN": [100.0, 100.0, 50.0, 200.0]})


def test_long_table_maps_codes_orgs_and_peers(ctx):
    out = foundry.to_observations(_table(), _mapping(indicator_codes={"AE12": "ae_12hr_wait"}), ctx)
    obs = out["observations"]
    assert set(obs["org_code"]) == {"RWP", "RLQ"}          # alias -> ODS code; XYZ out of scope
    assert (obs["indicator_id"] == "ae_12hr_wait").all()
    assert obs.loc[obs["period_end"] == "2026-09-30", "value"].iloc[0] == pytest.approx(0.10)
    assert len(out["peers"]) == 4                            # out-of-scope orgs still count as peers
    oct_comp = obs.loc[obs["period_end"] == "2026-10-31", "comparator_value"].iloc[0]
    assert oct_comp == pytest.approx((12 + 5 + 40) / 350)


def test_unknown_indicators_dropped_and_missing_column_explained(ctx):
    out = foundry.to_observations(_table(), _mapping(), ctx)  # AE12 not mapped -> dropped
    assert len(out["observations"]) == 0
    with pytest.raises(KeyError, match="not in the table"):
        foundry.to_observations(_table(), _mapping(columns={"org_code": "NOPE"}), ctx)


def test_wide_layout(ctx):
    t = pd.DataFrame({"ORG": ["RWP"], "MONTH": ["2026-10-31"], "PCT12": [8.0]})
    m = {"layout": "wide", "value_scale": 0.01, "wide_indicators": {"PCT12": "ae_12hr_wait"},
         "columns": {"org_code": "ORG", "period_end": "MONTH"}}
    obs = foundry.to_observations(t, m, ctx)["observations"]
    assert obs["value"].iloc[0] == pytest.approx(0.08)


def test_pipeline_runs_with_foundry_settings(ctx, monkeypatch, tmp_path):
    from qhorizon import pipeline
    monkeypatch.setenv("QH_SETTINGS", "settings.foundry.yaml")
    c = config.load()
    assert c.settings["adapters"] == ["foundry"] and c.settings["breadth"] is None
    foundry.set_table(_table())
    monkeypatch.setattr(foundry, "load_mapping", lambda root: _mapping(
        source={"kind": "table"}, indicator_codes={"AE12": "ae_12hr_wait"}))
    r = pipeline.run(c)
    assert (r.signals["indicator_id"] == "ae_12hr_wait").any()


def test_html_report_is_self_contained(ctx, monkeypatch, tmp_path):
    from qhorizon import pipeline, report
    monkeypatch.setenv("QH_SETTINGS", "settings.foundry.yaml")
    foundry.set_table(_table())
    monkeypatch.setattr(foundry, "load_mapping", lambda root: _mapping(
        source={"kind": "table"}, indicator_codes={"AE12": "ae_12hr_wait"}))
    out = report.write(pipeline.run(config.load()), tmp_path / "r.html")
    text = out.read_text(encoding="utf-8")
    assert text.startswith("<!DOCTYPE html>") and "Quality horizon (Foundry test)" in text
    assert "<script src=" not in text                      # nothing fetched from the internet
    assert 'data-status="' in text and "A&amp;E 12-hour" in text
