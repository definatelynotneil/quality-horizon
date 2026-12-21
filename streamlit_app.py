"""Quality horizon: Streamlit front end.

Run locally with:  streamlit run streamlit_app.py
"""
from __future__ import annotations

import html
from functools import partial
from urllib.parse import urlencode

import pandas as pd
import streamlit as st

from qhorizon import breadth, breadth_view, charts, config, dictionary, drilldown, history, pipeline, single_view, small_multiples, summary
from qhorizon.signals.engine import COMBINE_NOTE

st.set_page_config(page_title="Quality horizon", page_icon="🔭", layout="wide")

ICON = {"adverse": "▲", "watch": "●", "ok": "✓", "unassessed": "?", "missing": "○", "closed": "⊘", "context": "·"}
LABEL = {"adverse": "Adverse", "watch": "Watch", "ok": "OK", "unassessed": "Unassessed",
         "missing": "Missing", "closed": "Closed data", "context": "Context"}
TINT = {"adverse": "#F5DED2", "watch": "#FBEBCB", "ok": "#D7E6D9", "unassessed": "#F1E4EF",
        "missing": "#FFFFFF", "closed": "#FFFFFF", "empty": "#FFFFFF"}


@st.cache_data(show_spinner="Loading indicators…")
def load(as_of: str | None):
    r = pipeline.run(config.load(as_of=as_of))
    return r.signals, r.observations, r.peers, r.ctx, r.warnings


signals, observations, peers, ctx, warnings = load(None)
S = ctx.settings
C = S["colours"]

st.markdown(
    f"""<style>
    h1, h2, h3 {{ color: {C['heading']}; }}
    table.qh {{ border-collapse: separate; border-spacing: 2px; width: 100%; font-size: 0.85rem; }}
    table.qh th {{ background: {C['heading']}; color: white; padding: 6px; font-weight: 600; text-align: center; }}
    table.qh th.row {{ text-align: left; background: #F2F2F2; color: #2B2B2B; }}
    table.qh td {{ padding: 6px 8px; vertical-align: top; border-radius: 4px; line-height: 1.5; }}
    table.qh td.missing {{ border: 1px dashed {C['primary']}; }}
    .qh-key span {{ margin-right: 1.2rem; font-size: 0.85rem; }}
    .adverse {{ color: {C['adverse']}; font-weight: 700; }} .watch {{ color: #8A5A00; font-weight: 700; }}
    .ok {{ color: {C['favourable']}; }} .missing, .unassessed, .closed {{ color: {C['primary']}; }} .muted {{ color: #6B6B6B; }}
    </style>""",
    unsafe_allow_html=True,
)

# --------------------------------------------------------------------------- sidebar
# Sidebar widgets are bound to URL query parameters so a click-through link (or a shared URL)
# keeps the same sidebar settings.
def _icb_changed():
    pool = ctx.organisations if st.session_state["icb"] == "All" else \
        ctx.organisations[ctx.organisations["icb_name"] == st.session_state["icb"]]
    st.session_state["orgs"] = pool["short_name"].tolist()


with st.sidebar:
    st.header("Filters")
    icbs = ["All"] + sorted(ctx.organisations["icb_name"].unique())
    icb = st.selectbox("ICB", icbs, key="icb", bind="query-params", on_change=_icb_changed)
    org_pool = ctx.organisations if icb == "All" else ctx.organisations[ctx.organisations["icb_name"] == icb]
    orgs = st.multiselect("Organisations", org_pool["short_name"].tolist(), default=org_pool["short_name"].tolist(),
                          key="orgs", bind="query-params")
    services = ["All"] + sorted(signals.loc[~signals["status"].isin(["missing", "closed"]), "service"].dropna().unique())
    service = st.selectbox("Service area", services, key="service", bind="query-params",
                           help="A kind of service, across organisations (e.g. Orthopaedics). Missing measures come from the catalogue and are shown only when Service is All.")
    rows_by = st.radio("Rows", ["Organisation", "ICB", "Service"], horizontal=True, key="rows", bind="query-params")
    show_missing = st.toggle("Count missing measures", value=True, key="missing", bind="query-params")
    show_closed = st.toggle("Show closed-data measures", value=False, key="closed", bind="query-params",
                            help="Measures that exist in closed datasets (e.g. Model NHS), out of scope for the public prototype.")
    st.caption(f"Out-of-date checks are measured from {ctx.as_of:%d %b %Y}.")

view = signals[signals["org"].isin(orgs)]
if service != "All":
    view = view[view["service"] == service]
if not show_missing:
    view = view[view["status"] != "missing"]
if not show_closed:
    view = view[view["status"] != "closed"]
# "Service" rows are services as units within an organisation (e.g. UHCW · Orthopaedics).
row_col = {"Organisation": "org", "ICB": "icb", "Service": "service_unit"}[rows_by]

st.title(S["title"])
st.caption(S["area_name"])
for w in warnings:
    st.warning(w)

OVERVIEW_TAB, CHARTS_TAB, DETAIL_TAB = "Overview", "Indicator charts", "Single indicator view"
tab_overview, tab_trends, tab_charts, tab_detail, tab_dictionary, tab_method, tab_experiments = st.tabs(
    [OVERVIEW_TAB, "Signal trends", CHARTS_TAB, DETAIL_TAB, "Data dictionary", "Method", "Experiments"],
    key="tab", bind="query-params")
with tab_experiments:
    st.caption("Earlier and experimental views, kept for comparison. They use the same sidebar filters.")
    tab_archive, tab_families, tab_breadth = st.tabs(["Overview (archive)", "Families", "Signal breadth"],
                                                     key="exp", bind="query-params")
# Sidebar query parameters to carry through every in-app link.
KEEP = [(k, v) for k in st.query_params for v in st.query_params.get_all(k)]


def fmt_value(v, unit):
    if v is None or pd.isna(v):
        return "–"
    if unit == "proportion":
        return f"{v:.1%}"
    if unit == "score":
        return f"{v:.1f}/10"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


# --------------------------------------------------------------------------- overview (archive): the first table version
with tab_archive:
    scored = view[view["status"].isin(["adverse", "watch", "ok", "unassessed"])]
    fams = summary.families(view, ctx.catalogue, S.get("headline_exclude_families", []))
    m = st.columns(5)
    m[0].metric("Organisations", view["org"].nunique())
    m[1].metric("▲ Adverse signals", int((scored["status"] == "adverse").sum()))
    m[2].metric("● Watch signals", int((scored["status"] == "watch").sum()))
    m[3].metric("Families flagging", f"{(fams['state'] == 'flagging').sum()} / {len(fams)}",
                help="Organisation × family pairs with at least one adverse or watch signal.")
    m[4].metric("Families unknown", f"{(fams['state'] == 'unknown').sum()} / {len(fams)}",
                help="Organisation × family pairs with nothing assessed at all.")

    st.markdown(
        '<div class="qh-key">' + "".join(
            f'<span class="{k}">{ICON[k]} {LABEL[k]}</span>' for k in ["adverse", "watch", "ok", "unassessed", "missing", "closed"])
        + f'<span class="muted">◷ out of date</span></div>', unsafe_allow_html=True)

    g = summary.grid(view, row_col, S["domains"], S["types"])
    row_values = sorted(view[row_col].dropna().unique())
    head1 = '<tr><th class="row"></th>' + "".join(f'<th colspan="{len(S["types"])}">{d}</th>' for d in S["domains"]) + "</tr>"
    head2 = '<tr><th class="row"></th>' + "".join(f"<th>{t}</th>" for _ in S["domains"] for t in S["types"]) + "</tr>"
    body = []
    for rv in row_values:
        cells = [f'<th class="row">{html.escape(str(rv))}</th>']
        for d in S["domains"]:
            for t in S["types"]:
                hit = g[(g[row_col] == rv) & (g["domain"] == d) & (g["type"] == t)]
                c = hit.iloc[0] if len(hit) else pd.Series(dtype=int)
                w = summary.worst(c)
                parts = [f'<span class="{k}">{ICON[k]}&#8239;{int(c[k])}</span>'
                         for k in ["adverse", "watch", "ok", "unassessed", "missing", "closed"] if len(c) and c.get(k, 0)]
                if len(c) and c.get("stale", 0):
                    parts.append(f'<span class="muted">◷{int(c["stale"])}</span>')
                cls = "missing" if w in ("missing", "closed", "empty") else ""
                cells.append(f'<td class="{cls}" style="background:{TINT[w]}">{" ".join(parts) or "<span class=muted>–</span>"}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    st.markdown(f'<table class="qh">{head1}{head2}{"".join(body)}</table>', unsafe_allow_html=True)
    st.caption(COMBINE_NOTE + " Missing: a catalogue measure expected for this kind of organisation with no data loaded"
               + ". Closed data: the measure exists in a closed dataset that is out of scope for now (hidden unless switched on).")

    st.subheader("Explore")
    f = st.columns(4)
    pick_row = f[0].selectbox(rows_by, ["All"] + row_values)
    pick_domain = f[1].selectbox("Domain", ["All"] + S["domains"])
    pick_type = f[2].selectbox("Type", ["All"] + S["types"])
    pick_status = f[3].multiselect("Status", list(LABEL), default=["adverse", "watch"])
    table = view.copy()
    if pick_row != "All":
        table = table[table[row_col] == pick_row]
    if pick_domain != "All":
        table = table[table["domain"] == pick_domain]
    if pick_type != "All":
        table = table[table["type"] == pick_type]
    if pick_status:
        table = table[table["status"].isin(pick_status)]
    order = {k: i for i, k in enumerate(["adverse", "watch", "unassessed", "ok", "missing", "closed", "context"])}
    table = table.assign(_o=table["status"].map(order)).sort_values(["_o", "org", "domain", "name"])
    shown = pd.DataFrame({
        "Status": table["status"].map(lambda s: f"{ICON.get(s, '')} {LABEL.get(s, s)}"),
        "Organisation": table["org"], "Site": table["site"], "Indicator": table["name"],
        "Value": [fmt_value(v, u) for v, u in zip(table["value"], table.get("unit", ""))],
        "Period": table["period_label"], "National": table["national_state"], "Local": table["local_state"],
        "Domain": table["domain"], "Type": table["type"], "Out of date": table["stale"].map({True: "◷", False: ""}),
        "Source": table["source"],
    })
    st.caption(f"{len(shown)} rows. Select a row to open it in Single indicator view.")
    ev = st.dataframe(shown, hide_index=True, width="stretch", on_select="rerun",
                      selection_mode="single-row", key="explore")
    if ev and ev.selection.rows:
        st.session_state["detail_key"] = table.index[ev.selection.rows[0]]
        st.info("Opened in the **Single indicator view** tab.")

# --------------------------------------------------------------------------- overview: small multiples matrix
with tab_overview:
    st.markdown(f"<style>{small_multiples.css(C)}</style>", unsafe_allow_html=True)
    st.subheader("Quality matrix at a glance")
    st.caption("Each cell is one row × domain × Donabedian type. Columns count indicator results by status on one "
               "scale shared by every cell, so heights compare across the whole grid. The cell background is "
               "tinted by the worst status in the cell. Hover a cell for its counts. "
               f"**Click a cell** to see its indicators as charts in the {CHARTS_TAB} tab; click a row name to see "
               "the whole row.")
    st.markdown(small_multiples.legend_html(C, show_closed), unsafe_allow_html=True)
    g2 = summary.grid(view, row_col, S["domains"], S["types"])

    def cell_href(rv, d, t):
        return drilldown.link(KEEP, CHARTS_TAB, drilldown.cell_filters(
            row_col, rv, d, t, ctx.organisations, service))

    st.markdown(small_multiples.matrix_html(g2, row_col, sorted(view[row_col].dropna().unique()), S["domains"],
                                            S["types"], C, TINT, show_closed, href=cell_href),
                unsafe_allow_html=True)
    st.caption("Unassessed: data is loaded but no statistical test could be applied (for example too few time points "
               "or no comparator). Missing: a public catalogue measure expected for this kind of organisation with no "
               "data loaded. A dashed plum border marks a cell with nothing assessed. Switch off \"Count missing "
               "measures\" in the sidebar to see only results with data loaded, which also rescales the columns.")

# --------------------------------------------------------------------------- signal trends
@st.cache_data(show_spinner=False)
def signal_history(months: int):
    folder = ctx.root / S.get("history", {}).get("dir", "data/derived/history")
    fp = history.fingerprint(observations, S)
    h = history.load(folder, fp, months)
    if h is None:
        bar = st.progress(0.0, "Rebuilding past months' signals (about 40 seconds; run "
                               "scripts/build_signal_history.py to save this)…")
        h = history.build(ctx, observations, peers, months, progress=lambda f: bar.progress(f))
        bar.empty()
        try:
            history.save(h, folder, fp)
        except OSError:
            pass
    return h


def _open_detail(chart_key: str, keys: list[list[dict]]):
    """Click on a Signal trends block: open that indicator in the single indicator view."""
    pts = st.session_state[chart_key].selection.get("points", [])
    if not pts:
        return
    k = keys[pts[0].get("curve_number", 0)][pts[0].get("point_index", 0)]
    hit = signals[(signals["org_code"] == k["org_code"]) & (signals["site"] == k["site"]) &
                  (signals["indicator_id"] == k["indicator_id"])]
    if len(hit):
        st.session_state["detail_key"] = hit.index[0]
        st.session_state["tab"] = DETAIL_TAB


with tab_trends:
    H = S.get("history", {})
    st.subheader("How have signals changed?")
    st.caption("One chart per organisation; switch to Service to see each unit within an organisation (e.g. "
               "UHCW · Orthopaedics). Each column is what the dashboard would have shown at that month end, using only data "
               "whose period had ended by then. Each block is one indicator signal: hover for the reading, **click a "
               "block** to open that indicator in the single indicator view.")
    hist = signal_history(int(H.get("months", 24)))
    hv = hist[hist["org"].isin(orgs)]
    if service != "All":
        hv = hv[hv["service"] == service]
    tc = st.columns([1.3, 2, 2, 2])
    level = tc[0].radio("One chart per", ["Organisation", "Service"], key="tr_level", bind="query-params",
                        help="Service = organisation · service area, e.g. UHCW · Orthopaedics.")
    tr_org = tc[1].multiselect("Organisation", sorted(hv["org"].unique()), key="tr_org", bind="query-params",
                               placeholder="All", help="Pick one organisation to see each of its services.")
    tr_area = tc[2].multiselect("Service area", sorted(hv["service"].dropna().unique()), key="tr_service",
                                bind="query-params", placeholder="All")
    tr_dom = tc[3].multiselect("Domain", [d for d in S["domains"] if d in set(hv["domain"])], key="tr_domain",
                               bind="query-params", placeholder="All")
    tc2 = st.columns([1.6, 1.2, 2, 1, 1])
    tr_status = tc2[0].multiselect("Signals", ["adverse", "watch"], default=["adverse", "watch"], key="tr_status",
                                   bind="query-params", format_func=lambda k: drilldown.STATUS_LABEL[k])
    split = tc2[1].toggle("Hatch carry-overs", value=True, key="tr_split", bind="query-params",
                          help="Hatched = signal carried over from an earlier month with no new data.")
    tr_sort = tc2[2].selectbox("Sort", list(history.SORTS), format_func=lambda k: history.SORTS[k],
                               key="tr_sort", bind="query-params")
    months = tc2[3].selectbox("Months", [12, 24], index=1 if int(H.get("months", 24)) >= 24 else 0,
                              key="tr_months", bind="query-params")
    per_row = tc2[4].selectbox("Per row", [1, 2, 3, 4], index=0, key="tr_cols", bind="query-params")
    if len(hv):
        hv = hv[hv["month"] >= sorted(hv["month"].unique())[-months]]
    if tr_org:
        hv = hv[hv["org"].isin(tr_org)]
    if tr_area:
        hv = hv[hv["service"].isin(tr_area)]
    if tr_dom:
        hv = hv[hv["domain"].isin(tr_dom)]
    if not len(hv):
        st.info("No results for these filters.")
    else:
        by = "service_unit" if level == "Service" else "org"
        counts = history.monthly_counts(hv, by=by)
        allc = history.monthly_counts(hv.assign(all="All"), by="all")
        last = hv["month"].max()
        t = history.transitions(hv, last)
        m = st.columns(4)
        now = allc.iloc[-1]
        m[0].metric(f"Adverse at {last:%b %Y}", int(now["adverse"]),
                    delta=int(now["adverse"] - allc.iloc[-2]["adverse"]) if len(allc) > 1 else None,
                    delta_color="inverse", help="Change from the month before.")
        m[1].metric(f"Watch at {last:%b %Y}", int(now["watch"]),
                    delta=int(now["watch"] - allc.iloc[-2]["watch"]) if len(allc) > 1 else None, delta_color="inverse")
        m[2].metric("New / continuing / resolved", f"{t['new']} / {t['continuing']} / {t['resolved']}",
                    help="Adverse or watch signals this month that were not signals last month (new), were "
                         "(continuing), or signals last month that are not now (resolved).")
        m[3].metric("Results with new data this month", f"{int(now['updated'])} of {int(now['results'])}")
        st.markdown(charts.trend_legend_html(C, tr_status, split), unsafe_allow_html=True)

        names = history.order(counts, tr_sort, by=by)
        month_list = sorted(hv["month"].unique())
        cols = None
        for i, name in enumerate(names):
            if i % per_row == 0:
                cols = st.columns(per_row)
            c = counts[counts[by] == name]
            cn = c.iloc[-1]
            org, _, area = name.partition(" · ") if by == "service_unit" else (name, "", "")
            title = f"{name}<br><sup>{int(cn['adverse'])} adverse, {int(cn['watch'])} watch now · " \
                    f"{int(cn['updated'])} of {int(cn['results'])} results updated in {last:%b %Y}</sup>"
            key = f"tr_chart_{name}"
            fig, keys = charts.signal_blocks(hv[hv[by] == name], month_list, C, tr_status, split, title)
            with cols[i % per_row]:
                st.plotly_chart(fig, width="stretch", key=key, on_select=partial(_open_detail, key, keys),
                                selection_mode="points")
                f = {"org": [org]} | ({"service": [area]} if area else {}) | ({"domain": tr_dom} if tr_dom else {})
                href = drilldown.link(KEEP, CHARTS_TAB, f)
                st.markdown(f'<div style="font-size:.8rem;margin:-.8rem 0 .6rem">'
                            f'<a href="{html.escape(href)}" target="_self">Open all of {html.escape(name)} in '
                            f'{CHARTS_TAB}</a></div>', unsafe_allow_html=True)
        st.plotly_chart(charts.updates_chart(allc, C), width="stretch", key="tr_updates")
        st.caption("Dark: results whose latest period changed since the month before. Grey: the same result carried "
                   "forward. Monthly sources (A&E, cancer, RTT, diagnostics, HCAI) update most months; annual "
                   "surveys, ratings and registry figures stay grey for long stretches.")
    with st.expander("How this works, and what a click sets"):
        st.markdown(open(ctx.root / "docs" / "signal-trends.md").read())

# --------------------------------------------------------------------------- indicator charts (click-through)
with tab_charts:
    D = drilldown
    st.markdown(f"<style>{D.css(C)}</style>", unsafe_allow_html=True)
    st.subheader("Indicator charts")
    pool = D.annotate(view)
    K = D.KEYS
    crumb_slot = st.empty()

    def ms(col, label, options, key, default=None, fmt=str, help=None):  # noqa: A002
        return col.multiselect(label, options, default=default or [], key=K[key], bind="query-params",
                               format_func=fmt, placeholder="All", help=help)

    r1 = st.columns(4)
    f = {
        "org": ms(r1[0], "Organisation", sorted(pool["org"].dropna().unique()), "org"),
        "service": ms(r1[1], "Service area", sorted(pool["service"].dropna().unique()), "service",
                      help="With Organisation, picks one service, e.g. UHCW + Orthopaedics."),
        "domain": ms(r1[2], "Domain", [d for d in S["domains"] if d in set(pool["domain"])], "domain"),
        "type": ms(r1[3], "Donabedian type", [t for t in S["types"] if t in set(pool["type"])], "type"),
    }
    r2 = st.columns(4)
    f["status"] = ms(r2[0], "Status", D.CHARTED, "status", D.DEFAULT_STATUSES, lambda k: D.STATUS_LABEL[k],
                     "What an Overview cell counts, apart from Missing (no data, so nothing to chart).")
    f["raised_by"] = ms(r2[1], "Signal raised by", list(D.RAISED_BY), "raised_by", fmt=lambda k: D.RAISED_BY[k],
                        help="National position (funnel, published band, registry or gap to comparator) or local "
                             "change (SPC special cause, concern). Adverse always comes from national position.")
    f["chart"] = ms(r2[2], "Chart available", list(D.CHARTS), "chart", fmt=lambda k: D.CHARTS[k],
                    help="Pick SPC chart to see only indicators with a long enough series for an SPC chart.")
    f["stale"] = r2[3].radio("Out of date", list(D.STALE), format_func=lambda k: D.STALE[k], horizontal=True,
                             key=K["stale"], bind="query-params")
    r3 = st.columns([2, 2, 1])
    f["search"] = r3[0].text_input("Search indicator, organisation, site or service", key=K["search"],
                                   bind="query-params")
    sort_by = r3[1].selectbox("Sort", list(D.SORTS), format_func=lambda k: D.SORTS[k], key=K["sort"],
                              bind="query-params")
    limit = r3[2].selectbox("Show", D.LIMITS, index=1, format_func=lambda n: "All" if n == 0 else f"First {n}",
                            key=K["limit"], bind="query-params")

    picked = ([f"{f['org'][0]} · {f['service'][0]}"] if len(f["org"]) == 1 and len(f["service"]) == 1 else
              [v for k in ("org", "service") for v in f[k]]) + [v for k in ("domain", "type") for v in f[k]]
    back, reset = D.link(KEEP, OVERVIEW_TAB, {}), D.link(KEEP, CHARTS_TAB, {})
    crumb = (f"Showing <b>{html.escape(' · '.join(picked))}</b>. " if picked else
             "Click a cell in the Overview to open its indicators here, or set the filters yourself. ")
    crumb_slot.markdown(f'<div class="dd-crumb">{crumb}<a href="{html.escape(back)}" target="_self">Back to '
                        f'Overview</a> · <a href="{html.escape(reset)}" target="_self">Reset filters</a></div>',
                        unsafe_allow_html=True)

    hits = D.sort(D.apply_filters(pool[pool["status"].isin(D.CHARTED)], f), sort_by, S["domains"], S["types"])
    no_data = D.apply_filters(pool[pool["status"].isin(["missing", "closed"])],
                              {k: v for k, v in f.items() if k in ("org", "service", "domain", "type", "search")})
    counts = hits["status"].value_counts()
    st.markdown(" &nbsp; ".join(
        f'<span class="{k}">{D.STATUS_ICON[k]} {int(counts.get(k, 0))} {D.STATUS_LABEL[k].lower()}</span>'
        for k in D.CHARTED if counts.get(k, 0)) + (f' &nbsp; <span class="muted">○ {len(no_data)} with no data '
                                                     f'(listed at the end)</span>' if len(no_data) else ""),
                unsafe_allow_html=True)
    shown = hits if limit == 0 else hits.head(limit)
    if len(shown) < len(hits):
        st.caption(f"Showing the first {len(shown)} of {len(hits)}. Change **Show** to see more.")
    if not len(hits):
        st.info("No indicators match these filters.")

    last_group = None
    for idx, x in shown.iterrows():
        g = D.group_label(x, sort_by)
        if g and g != last_group:
            st.markdown(f'<div class="dd-group">{html.escape(g)}</div>', unsafe_allow_html=True)
            last_group = g
        detail_href = D.link(KEEP, DETAIL_TAB, {}) + "&" + urlencode({"indicator": x["indicator_id"],
                                                                       "org": x["org_code"]})
        st.markdown(D.card_header(x, C, detail_href, fmt_value), unsafe_allow_html=True)
        series = observations[(observations["org_code"] == x["org_code"]) & (observations["site"] == x["site"]) &
                              (observations["indicator_id"] == x["indicator_id"])].sort_values("period_end")
        figs = []
        ld, nd = x["local_detail"] or {}, x["national_detail"] or {}
        if x["chart"] == "spc":
            dates = list(series.dropna(subset=["value"])["period_end"])
            figs.append(charts.control_chart(dates, ld, x["local_method"], C, x["polarity"], x["unit"], height=260))
        if x["national_method"] in ("funnel_proportion", "funnel_rate") and "p0" in nd:
            pp, k_, n_ = D.national_pool(x, observations, peers, ctx.indicators)
            figs.append(charts.funnel(nd, pp, x["org_code"], x["org"], C, target=(k_, n_), height=260,
                                      title="National position: funnel against England"))
        if x["chart"] != "spc" and len(series) > 1:
            figs.append(charts.trend(series, C, x["unit"], height=260))
        if not figs:
            # A single published value: compare it with the published comparator and with the same
            # indicator elsewhere in the area, which is all the public snapshot holds.
            same = signals[(signals["indicator_id"] == x["indicator_id"]) & signals["status"].isin(D.CHARTED)]
            if same["value"].notna().any():
                figs.append(charts.comparison_strip(same, idx, C, x["unit"], x["polarity"], x["comparator_value"],
                                                    x["comparator_label"] or ""))
        if figs:
            cols = st.columns(2)
            for i, fig in enumerate(figs[:2]):
                cols[i].plotly_chart(fig, width="stretch", key=f"dd_{idx}_{i}")
            if x["chart"] == "none":
                den = series["denominator"].iloc[-1] if len(series) else None
                extra = [f"{den:,.0f} records analysed" if den is not None and pd.notna(den) else "",
                         f"[source]({x['source_url']})" if x.get("source_url") else ""]
                cols[1].caption("Single published value, so no SPC or funnel. The dot plot shows this result against "
                                + ("the published comparator and " if pd.notna(x["comparator_value"]) else "")
                                + "the same indicator at other local organisations or sites. "
                                + " · ".join(e for e in extra if e))
        else:
            st.caption("Single published value with nothing to compare it with; the status comes from the "
                       "judgement above.")

    if len(no_data):
        with st.expander(f"○ {len(no_data)} expected measures with no data in this selection"):
            st.dataframe(no_data[["status", "org", "name", "domain", "type", "service", "source"]]
                         .assign(status=no_data["status"].map(D.STATUS_LABEL)), hide_index=True, width="stretch")

    with st.expander("Filters, defaults and what a click sets"):
        st.markdown(open(ctx.root / "docs" / "indicator-charts.md").read())


# --------------------------------------------------------------------------- families
with tab_families:
    st.subheader("Which families are flagging, and which are unknown?")
    st.caption("A family is flagging if any indicator in it is adverse or watch, and unknown if nothing in it is "
               "assessed. Families excluded from the headline: " + ", ".join(S.get("headline_exclude_families", [])))
    fams = summary.families(view, ctx.catalogue, S.get("headline_exclude_families", []))
    if len(fams):
        mark = {"flagging": "▲ flagging", "ok": "✓ ok", "unknown": "○ unknown"}
        pv = fams.assign(label=fams["family"] + " " + fams["family_name"], v=fams["state"].map(mark)) \
            .pivot(index="org", columns="label", values="v")

        def colour(v):
            return {"▲ flagging": f"background-color:{TINT['adverse']}", "✓ ok": f"background-color:{TINT['ok']}"}.get(
                v, f"background-color:{TINT['unassessed']}; color:{C['primary']}")
        st.dataframe(pv.style.map(colour), width="stretch")


# --------------------------------------------------------------------------- signal breadth
@st.cache_data(show_spinner=False)
def load_breadth(folder: str):
    return breadth.load(ctx.root / folder)


@st.cache_data(show_spinner="Comparing signals with random sets…")
def breadth_results(mode: str, cut: float):
    return breadth_view.run(signals, built, ctx.catalogue, ctx.indicators, mode, BC, cut,
                            S.get("headline_exclude_families", []))


with tab_breadth:
    BC = S["breadth"]
    built = load_breadth(BC["maps_dir"])
    st.subheader("Is this one problem or several?")
    st.caption("Signals that usually move together tell one story; signals that don't are separate pieces of "
               "information. This view uses relationships learnt from national data for acute trusts, so it "
               "complements the hand-built families rather than replacing them.")
    if built is None:
        st.info("The breadth maps have not been built yet. Run `python scripts/build_breadth_maps.py`.")
    else:
        top = st.columns([2, 2])
        mode = top[0].radio("Signals", list(breadth.MODES), horizontal=True,
                            format_func=lambda m: breadth.MODES[m]["label"],
                            help="Change: SPC special cause, concern, at the latest point; read against how indicators "
                                 "move together month to month within a trust. Level: national position "
                                 f"{' or '.join(BC['level_states'])}; read against which indicators tend to be poor "
                                 "in the same trusts.")
        cut = top[1].slider("Story grouping (1 − r cut on the tree)", 0.3, 1.0, float(BC["story_cut"]), 0.05,
                            help="Signals joined on the tree below this height count as one story. Lower = stricter.")
        res_all, groups = breadth_results(mode, cut)
        res_all = {o: r for o, r in res_all.items() if o in orgs}
        st.markdown("**Across the selected organisations**")
        st.dataframe(breadth_view.summary_table(res_all), hide_index=True, width="stretch")
        st.caption("Independent signals: the effective number of separate pieces of information among the signals on "
                   "the map (1 = all tell the same story; equal to the count = all unrelated). Expected by chance: "
                   "the average for random sets of the same size drawn from the indicators this organisation has. "
                   "Signals not on the map (e.g. CQC survey questions, NJR) are grouped by catalogue cluster and "
                   "left out of the effective number.")

        with_signals = [o for o, r in res_all.items() if r["k"]]
        if with_signals:
            org = st.selectbox("Organisation", with_signals)
            r = res_all[org]
            m = st.columns(4)
            m[0].metric("Signals", r["k"], help=f"{r['placed']} on the map, {r['unplaced']} not")
            m[1].metric("Independent signals", "–" if pd.isna(r["effective_n"]) else f"{r['effective_n']:.1f}",
                        help="Among the signals on the map.")
            m[2].metric("Expected by chance", "–" if pd.isna(r.get("null_effective_n")) else
                        f"{r['null_effective_n']:.1f}")
            m[3].metric("Stories", len(r["stories"]), help=breadth_view.verdict(r))
            left, right = st.columns([1, 1])
            with left:
                st.markdown("**Stories**")
                st.markdown(breadth_view.stories_html(r, C), unsafe_allow_html=True)
                st.caption("% unique: the share of this signal not already explained by the organisation's other "
                           "signals on the map (1 − R²). Low values mean the others already tell that story.")
            with right:
                mp = built["maps"][breadth.MODES[mode]["map"]]
                names = ctx.indicators.set_index("id")["name"].to_dict()
                st.plotly_chart(breadth_view.tree_figure(
                    mp, names, r["signal_ids"], r["available"], cut, C,
                    "Map: " + ("moving together over time" if mode == "change" else "poor in the same trusts")),
                    width="stretch")
                st.caption("Orange: signalling here. Dark: assessed, no signal. Grey: not available for this "
                           "organisation. Dotted line: story grouping cut.")
        else:
            st.info("No signals of this kind for the selected organisations.")

        with st.expander("How this works, and how far to trust it"):
            meta = built["meta"]
            st.markdown(open(ctx.root / "docs" / "breadth.md").read())
            st.markdown(f"Maps built {meta['built']} from {meta['peer_trusts']} acute trusts. Effective number of "
                        f"indicators on each map: {meta['effective_number']['temporal']:.1f} of "
                        f"{len(built['maps']['temporal'])} (over time), "
                        f"{meta['effective_number']['cross_sectional']:.1f} of "
                        f"{len(built['maps']['cross_sectional'])} (across trusts).")
            noisy = meta["noisy"]["temporal"]
            if noisy:
                st.markdown("Too noisy month to month to place on the over-time map (their near-zero links mean "
                            "*can't tell*, not *independent*): " + ", ".join(noisy) + ".")
            cq = meta.get("cqc_check", {})
            if cq:
                rows = [{"Signals": k.split(":")[0], "CQC rating": k.split(":")[1].replace("cqc_", "").replace("_", "-"),
                         "Trusts": v["trusts"], "Signal count": v["k"], "Independent signals": v["effective_n"],
                         "Stories": v["stories"]} for k, v in cq.items()]
                st.markdown("**Outside check against CQC ratings** (Spearman correlation with rating, 1 inadequate to "
                            "4 outstanding; negative = more signals, worse rating):")
                st.dataframe(pd.DataFrame(rows).round(2), hide_index=True)

# --------------------------------------------------------------------------- detail
with tab_detail:
    SV = single_view
    data_rows = signals[~signals["status"].isin(["missing", "closed"])].copy()
    labels = SV.indicator_labels(data_rows)

    # Where the view was opened from: a click elsewhere in the app, or a link ?indicator=<id>&org=<ODS>.
    incoming = st.session_state.pop("detail_key", None)
    qp = st.query_params
    if incoming is None and "indicator" in qp:
        hit = data_rows[(data_rows["indicator_id"] == qp["indicator"]) &
                        (data_rows["org_code"] == qp.get("org", data_rows["org_code"]))]
        incoming = hit.index[0] if len(hit) else None
        del qp["indicator"]
        if "org" in qp:
            del qp["org"]
    if incoming in data_rows.index:
        x0 = data_rows.loc[incoming]
        st.session_state.update(sv_q="", sv_ind=x0["indicator_id"], sv_org=x0["org"], sv_site=x0["site"])

    def _jump_place():
        pick = st.session_state.get("sv_jump_place")
        if pick is not None:
            r = data_rows.loc[pick]
            st.session_state.update(sv_org=r["org"], sv_site=r["site"], sv_jump_place=None)

    def _jump_indicator():
        pick = st.session_state.get("sv_jump_ind")
        if pick is not None:
            r = data_rows.loc[pick]
            st.session_state.update(sv_q="", sv_ind=r["indicator_id"], sv_site=r["site"], sv_jump_ind=None)

    f = st.columns([2, 3, 2, 2])
    q = f[0].text_input("Search", key="sv_q", placeholder="indicator, organisation, site, service")
    pool = SV.search(data_rows, q)
    ind_opts = SV.indicator_options(pool) or SV.indicator_options(data_rows)
    if st.session_state.get("sv_ind") not in ind_opts:
        st.session_state["sv_ind"] = ind_opts[0]
    ind = f[1].selectbox(f"Indicator ({len(ind_opts)})", ind_opts, key="sv_ind", format_func=lambda i: labels[i])
    here = SV.places(data_rows, ind)
    org_opts = list(dict.fromkeys(here["org"]))
    if st.session_state.get("sv_org") not in org_opts:
        st.session_state["sv_org"] = org_opts[0]
    worst = here.groupby("org", sort=False)["status"].first()
    org_pick = f[2].selectbox("Organisation", org_opts, key="sv_org",
                              format_func=lambda o: f"{SV.ICON.get(worst[o], '')} {o}")
    site_opts = here.loc[here["org"] == org_pick, "site"].tolist()
    if st.session_state.get("sv_site") not in site_opts:
        st.session_state["sv_site"] = site_opts[0]
    site = f[3].selectbox("Site", site_opts, key="sv_site", format_func=lambda s_: s_ or "Whole organisation",
                          disabled=len(site_opts) == 1)
    key = here[(here["org"] == org_pick) & (here["site"] == site)].index[0]
    x = data_rows.loc[key]

    def _switcher(label, options, state_key, fmt, on_change, help=None):
        """Buttons when there are a few choices, a dropdown when there are many."""
        if len(options) <= 12:
            st.pills(label, options, key=state_key, format_func=fmt, on_change=on_change, help=help)
        else:
            st.selectbox(label, options, index=None, key=state_key, format_func=fmt, on_change=on_change,
                         placeholder=f"Choose one of {len(options)}…", help=help)

    others = here.drop(index=key)
    sib = SV.same_service(data_rows, x)
    sw = st.columns(2)
    if len(others):
        with sw[0]:
            _switcher(f"Same indicator, other organisations or sites ({len(others)})", others.index.tolist(),
                      "sv_jump_place", lambda i: SV.place_label(data_rows.loc[i]), _jump_place,
                      "Worst first. ▲ adverse · ● watch · ? unassessed · ✓ within limits")
    if len(sib):
        with sw[1]:
            _switcher(f"Other indicators for {x['service_unit']} ({len(sib)})", sib.index.tolist(), "sv_jump_ind",
                      lambda i: SV.indicator_label(data_rows.loc[i], labels), _jump_indicator, "Worst first.")
    st.divider()
    st.markdown(f"### {x['name']}")
    st.markdown(f"**{x['org']}**{' · ' + x['site'] if x['site'] else ''} · {x['domain']} · {x['type']} · {x['service']}")
    c = st.columns(4)
    c[0].metric("Latest value", fmt_value(x["value"], x["unit"]), help=x["period_label"])
    c[1].metric("Overall", f"{ICON.get(x['status'], '')} {LABEL.get(x['status'], x['status'])}")
    c[2].metric("National position", x["national_state"] or "–", help=f"Method: {x['national_method']}")
    c[3].metric("Local change", x["local_state"] or "–", help=f"Method: {x['local_method']}")
    if x["stale"]:
        st.warning(f"Out of date: latest period ends {x['period_end']:%d %b %Y}, {x['age_days']} days before the as-of date.")
    if x["provisional"]:
        st.caption("Latest period is provisional.")
    reason = (x["local_detail"] or {}).get("reason")
    if reason:
        st.caption(f"Local change: {reason}.")
    if isinstance(x.get("assurance"), str) and x["assurance"] not in ("", "no target"):
        st.caption(f"Assurance against target: {x['assurance']}.")
    if x["published_band"]:
        st.caption(f"Published judgement: {x['published_band']}")

    series = observations[(observations["org_code"] == x["org_code"]) & (observations["site"] == x["site"]) &
                          (observations["indicator_id"] == x["indicator_id"])].sort_values("period_end")
    cols = st.columns(2)
    nd, ld = x["national_detail"] or {}, x["local_detail"] or {}
    has_funnel = x["national_method"] in ("funnel_proportion", "funnel_rate") and "p0" in nd
    if has_funnel:
        pp, k_, n_ = drilldown.national_pool(x, observations, peers, ctx.indicators)
        cols[0].plotly_chart(charts.funnel(nd, pp, x["org_code"], x["org"], C, target=(k_, n_)), width="stretch")
        level = (lambda v: f"{v:.1f} per {int(nd['per']):,}") if nd.get("kind") == "rate" else (lambda v: f"{v:.1%}")
        cols[0].caption(
            f"England {level(nd['p0'])} across {nd['peers']} providers. Overdispersion: {nd['overdispersion']} "
            f"(φ = {nd['phi']:.1f}). At this volume the 99.8% limits are {level(nd['outer'][0])}–"
            f"{level(nd['outer'][1])}. No case-mix adjustment.")
    if "values" in ld:
        dates = list(series.dropna(subset=["value"])["period_end"])
        target = cols[1] if has_funnel else cols[0]
        target.plotly_chart(charts.control_chart(dates, ld, x["local_method"], C, x["polarity"], x["unit"]),
                            width="stretch")
        target.caption(f"Centre {fmt_value(ld['centre'], x['unit'])}, limits from the first {ld['baseline_points']} points. "
                       "Orange points: special cause, concern. Green points: special cause, improvement. "
                       "Special cause rules follow NHS England Making Data Count: a point outside the limits, a shift, "
                       "a trend, or two of three points beyond 2σ. The baseline includes seasonal variation.")
    if len(series) > 1 and series["comparator_value"].notna().any():
        cols[1].plotly_chart(charts.trend(series, C, x["unit"]), width="stretch")
    if len(here) > 1 and here["value"].notna().sum() > 1:
        st.plotly_chart(charts.comparison_strip(here, key, C, x["unit"], x["polarity"], x["comparator_value"],
                                                x["comparator_label"] or ""), width="stretch", key="sv_compare")
        st.caption("Latest value for every local organisation or site with this indicator; this one in colour. "
                   "Periods can differ where sources publish at different times.")
    with st.expander("Data"):
        st.dataframe(series[["period_label", "value", "numerator", "denominator", "comparator_value",
                             "published_band", "provisional", "note"]], hide_index=True, width="stretch")
    if x["source_url"]:
        st.markdown(f"Source: [{x['source']}]({x['source_url']})")

# --------------------------------------------------------------------------- data dictionary (was Coverage)
with tab_dictionary:
    st.subheader("Data dictionary")
    st.caption("Every catalogue measure and every indicator loaded: how it is measured, which way is better, how it is "
               "judged, where it comes from and how many organisations have data. A measure with several loaded "
               "indicators (for example NJR hip and knee ratios) has one row per indicator.")
    dd = dictionary.build(ctx.catalogue, ctx.indicators, signals)
    f = st.columns([2, 1, 1, 2])
    fam = f[0].selectbox("Family", ["All"] + sorted(ctx.catalogue["cluster"].unique()), key="dict_family")
    dom = f[1].selectbox("Domain", ["All"] + sorted(dd["Domain"].dropna().unique()), key="dict_domain")
    status = f[2].selectbox("Data status", ["All"] + sorted(dd["Data status"].unique()), key="dict_status")
    q = f[3].text_input("Search", key="dict_q")
    if fam != "All":
        dd = dd[dd["Family"] == fam]
    if dom != "All":
        dd = dd[dd["Domain"] == dom]
    if status != "All":
        dd = dd[dd["Data status"] == status]
    if q.strip():
        dd = dd[dd.astype(str).apply(" ".join, axis=1).str.lower().str.contains(q.strip().lower(), regex=False)]
    measures = dd.drop_duplicates("Catalogue ID")
    a, b, c3, d4 = st.columns(4)
    a.metric("Catalogue measures", measures["Catalogue ID"].nunique())
    b.metric("Measures with data loaded", int(dd.loc[dd["Data status"] == "Loaded", "Catalogue ID"].nunique()))
    c3.metric("Indicators loaded", int((dd["Indicator loaded"] != "").sum()))
    c3_quick = measures[(measures["Data status"] == "Not loaded") &
                        measures["Available to team"].fillna("").str.startswith("Yes")]
    d4.metric("Available to the team, no data yet", len(c3_quick),
              help="Quick wins: measures the team can already access that have no adapter yet.")
    st.dataframe(dd, hide_index=True, width="stretch", height=560)
    st.download_button("Download as CSV", dd.to_csv(index=False).encode(), "data_dictionary.csv", "text/csv")
    stale = signals[signals["stale"].fillna(False).astype(bool)]
    st.markdown(f"**Out of date:** {len(stale)} indicator results are older than their staleness rule.")
    if len(stale):
        st.dataframe(stale[["org", "site", "name", "period_label", "age_days", "source"]], hide_index=True,
                     width="stretch")

# --------------------------------------------------------------------------- method
with tab_method:
    st.markdown(open(ctx.root / "docs" / "method.md").read())
