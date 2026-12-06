from qhorizon import config, pipeline, summary


def test_pipeline_runs_and_every_org_has_rows():
    r = pipeline.run(config.load(as_of="2026-12-04"))
    assert not r.warnings
    assert set(r.signals["org_code"]) == set(r.ctx.org_codes)
    assert {"adverse", "watch", "ok", "missing"} <= set(r.signals["status"])


def test_catalogue_links_are_valid():
    ctx = config.load()
    assert set(ctx.indicators["catalogue_id"]) <= set(ctx.catalogue["id"])


def test_grid_counts_match_signals():
    r = pipeline.run(config.load(as_of="2026-12-04"))
    s = r.signals
    g = summary.grid(s, "org", ["Safety", "Effectiveness", "Experience"], ["Structure", "Process", "Outcome"])
    graded = s[s["domain"].isin(["Safety", "Effectiveness", "Experience"])
               & s["type"].isin(["Structure", "Process", "Outcome"])]
    assert g["adverse"].sum() == (graded["status"] == "adverse").sum()


def test_overview_v2_columns():
    from qhorizon import small_multiples
    r = pipeline.run(config.load(as_of="2026-12-04"))
    g = summary.grid(r.signals, "org", ["Safety", "Effectiveness", "Experience"], ["Structure", "Process", "Outcome"])
    tint = {k: "#FFFFFF" for k in ["adverse", "watch", "ok", "unassessed", "missing", "closed", "empty"]}
    out = small_multiples.matrix_html(g, "org", sorted(g["org"].unique()), ["Safety", "Effectiveness", "Experience"],
                                      ["Structure", "Process", "Outcome"], r.ctx.settings["colours"], tint)
    assert out.count('class="col"') == len(g["org"].unique()) * 9 * len(small_multiples.STATUSES)
    assert "▲" not in out and "✓" not in out and "○" not in out
