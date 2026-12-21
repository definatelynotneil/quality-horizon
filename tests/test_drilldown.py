from urllib.parse import parse_qs

from qhorizon import config, drilldown as D, pipeline

DOMAINS, TYPES = ["Safety", "Effectiveness", "Experience"], ["Structure", "Process", "Outcome"]


def _signals():
    return D.annotate(pipeline.run(config.load(as_of="2026-12-04")).signals)


def test_default_sort_puts_adverse_first_then_domain():
    s = _signals()
    s = D.sort(s[s["status"].isin(D.DEFAULT_STATUSES)], D.DEFAULT_SORT, DOMAINS, TYPES)
    rank = s["status"].map({k: i for i, k in enumerate(D.STATUS_ORDER)}).tolist()
    assert rank == sorted(rank)
    for _, g in s.groupby("status"):
        dom = g["domain"].map({d: i for i, d in enumerate(DOMAINS)}).tolist()
        assert dom == sorted(dom)


def test_cell_filters_and_link():
    f = D.cell_filters("org", "UHCW", "Safety", "Process", sidebar_service="All")
    assert f == {"org": ["UHCW"], "domain": ["Safety"], "type": ["Process"]}
    url = D.link([("rows", "Organisation"), ("tab", "Overview v2"), ("dd_q", "old")], "Indicator charts", f)
    q = parse_qs(url[1:])
    assert q == {"rows": ["Organisation"], "tab": ["Indicator charts"], "dd_org": ["UHCW"],
                 "dd_domain": ["Safety"], "dd_type": ["Process"]}
    assert D.cell_filters("service", "Cancer", None, None) == {"service": ["Cancer"]}


def test_filters_match_overview_cell_counts():
    s = _signals()
    cell = D.apply_filters(s, {"org": ["UHCW"], "domain": ["Safety"], "type": ["Process"]})
    raw = s[(s["org"] == "UHCW") & (s["domain"] == "Safety") & (s["type"] == "Process")]
    assert len(cell) == len(raw)
    spc = D.apply_filters(s, {"chart": ["spc"]})
    assert (spc["local_method"].isin(["laney_p", "xmr"])).all()


def test_no_provider_totals_in_peers():
    r = pipeline.run(config.load(as_of="2026-12-04"))
    assert not r.peers["org_code"].astype(str).str.upper().eq("TOTAL").any()


def test_data_dictionary_covers_catalogue_and_indicators():
    from qhorizon import dictionary
    r = pipeline.run(config.load(as_of="2026-12-04"))
    d = dictionary.build(r.ctx.catalogue, r.ctx.indicators, r.signals)
    assert set(d["Catalogue ID"]) == set(r.ctx.catalogue["id"]) | set(r.ctx.indicators["catalogue_id"])
    assert (d["Indicator loaded"] != "").sum() == len(r.ctx.indicators)


def test_signal_history_matches_today_and_marks_updates():
    from qhorizon import history
    r = pipeline.run(config.load(as_of="2026-12-04"))
    h = history.build(r.ctx, r.observations, r.peers, months=3)
    assert h["month"].nunique() == 3
    last = h[h["month"] == h["month"].max()]
    now = r.signals[r.signals["status"].isin(history.DATA_STATUSES)]
    assert (last["status"] == "adverse").sum() == (now["status"] == "adverse").sum()
    c = history.monthly_counts(h)
    assert len(c) == c["service_unit"].nunique() * 3
    assert (c["updated"] <= c["results"]).all()


def test_service_unit_click_sets_org_and_area():
    assert D.cell_filters("service_unit", "UHCW · Orthopaedics", "Safety", None) == {
        "org": ["UHCW"], "service": ["Orthopaedics"], "domain": ["Safety"]}


def test_trend_sort_trust_then_adverse():
    import pandas as pd
    from qhorizon import history
    m = pd.Timestamp("2026-10-31")
    c = pd.DataFrame({"service_unit": ["B · x", "A · y", "A · z"], "month": [m] * 3, "adverse": [5, 0, 2], "watch": [0, 3, 0]})
    assert history.order(c, "org_adverse") == ["A · z", "A · y", "B · x"]


def test_single_view_pickers():
    from qhorizon import single_view as SV
    r = pipeline.run(config.load(as_of="2026-12-04"))
    rows = r.signals[~r.signals["status"].isin(["missing", "closed"])]
    opts = SV.indicator_options(rows)
    assert len(opts) == rows["indicator_id"].nunique()
    labels = SV.indicator_labels(rows)
    assert len(set(labels.values())) == len(labels)
    p = SV.places(rows, "ae_12hr_dta")
    assert p["org"].nunique() > 1
    x = p.iloc[0]
    sib = SV.same_service(rows, x)
    assert (sib["org_code"] == x["org_code"]).all() and (sib["service"] == x["service"]).all()
    assert len(SV.search(rows, "trolley")) == len(p)
