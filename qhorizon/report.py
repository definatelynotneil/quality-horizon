"""A standalone, interactive HTML report of the dashboard.

One file, no server: the overview grid, the headline counts, and a list of
results that opens to show each one's charts. Plotly's JavaScript is embedded
once, so the file opens offline in any browser (about 5 MB). Built from the
same pipeline results as the Streamlit app, so the two always agree.

    from qhorizon import pipeline, report
    report.write(pipeline.run(), "quality-horizon-report.html")
"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.io as pio
from plotly.offline import get_plotlyjs

from qhorizon import charts, summary
from qhorizon.signals.engine import COMBINE_NOTE

ICON = {"adverse": "▲", "watch": "●", "ok": "✓", "unassessed": "?", "missing": "○", "closed": "⊘", "context": "·"}
LABEL = {"adverse": "Adverse", "watch": "Watch", "ok": "OK", "unassessed": "Unassessed",
         "missing": "Missing", "closed": "Closed data", "context": "Context"}
TINT = {"adverse": "#F5DED2", "watch": "#FBEBCB", "ok": "#D7E6D9", "unassessed": "#F1E4EF",
        "missing": "#FFFFFF", "closed": "#FFFFFF", "empty": "#FFFFFF"}
GRID_STATUSES = ["adverse", "watch", "ok", "unassessed", "missing"]
ORDER = {k: i for i, k in enumerate(["adverse", "watch", "unassessed", "ok", "context", "missing", "closed"])}

e = lambda s: html.escape("" if s is None or (isinstance(s, float) and pd.isna(s)) else str(s))  # noqa: E731


def fmt_value(v, unit):
    if v is None or pd.isna(v):
        return "–"
    if unit == "proportion":
        return f"{v:.1%}"
    if unit == "score":
        return f"{v:.1f}/10"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def _css(C: dict) -> str:
    return f"""
    body {{ font-family: "Segoe UI", Arial, sans-serif; color: #2B2B2B; margin: 0; background: #FAFAFA; }}
    header {{ background: {C['primary']}; color: white; padding: 18px 28px; }}
    header h1 {{ margin: 0; font-size: 1.6rem; }} header p {{ margin: 4px 0 0; opacity: .9; }}
    main {{ padding: 20px 28px; max-width: 1400px; }}
    h2 {{ color: {C['heading']}; margin-top: 28px; }}
    .bar {{ display: flex; gap: 16px; align-items: center; flex-wrap: wrap; margin: 8px 0 16px; }}
    .metrics {{ display: flex; gap: 14px; flex-wrap: wrap; }}
    .metric {{ background: white; border: 1px solid #E6E6E6; border-radius: 6px; padding: 10px 16px; min-width: 140px; }}
    .metric b {{ display: block; font-size: 1.5rem; }} .metric span {{ color: #6B6B6B; font-size: .85rem; }}
    table.qh {{ border-collapse: separate; border-spacing: 2px; width: 100%; font-size: .85rem; }}
    table.qh th {{ background: {C['heading']}; color: white; padding: 6px; font-weight: 600; }}
    table.qh th.row {{ text-align: left; background: #F2F2F2; color: #2B2B2B; }}
    table.qh td {{ padding: 6px 8px; border-radius: 4px; line-height: 1.5; }}
    table.qh td.missing {{ border: 1px dashed {C['primary']}; }}
    .adverse {{ color: {C['adverse']}; font-weight: 700; }} .watch {{ color: #8A5A00; font-weight: 700; }}
    .ok {{ color: {C['favourable']}; }} .missing, .unassessed, .closed {{ color: {C['primary']}; }}
    .muted {{ color: #6B6B6B; }} .key span {{ margin-right: 1.1rem; font-size: .85rem; }}
    details.res {{ background: white; border: 1px solid #E6E6E6; border-left: 5px solid #CCC; border-radius: 4px;
                   margin: 6px 0; }}
    details.res.st-adverse {{ border-left-color: {C['adverse']}; }} details.res.st-watch {{ border-left-color: {C['watch']}; }}
    details.res.st-ok {{ border-left-color: {C['favourable']}; }} details.res.st-unassessed {{ border-left-color: {C['primary']}; }}
    details.res summary {{ cursor: pointer; padding: 8px 12px; list-style: none; display: grid;
                           grid-template-columns: 110px 1.2fr 2fr 90px 110px; gap: 10px; font-weight: normal; color: #2B2B2B; }}
    details.res summary::-webkit-details-marker {{ display: none; }}
    details.res .body {{ padding: 4px 16px 14px; }} .charts {{ display: flex; flex-wrap: wrap; gap: 12px; }}
    .charts > div {{ flex: 1 1 520px; min-width: 380px; }}
    select, input {{ font-size: .95rem; padding: 4px 6px; }}
    footer {{ color: #6B6B6B; font-size: .8rem; padding: 20px 28px; }}
    """


def _grid_html(view: pd.DataFrame, S: dict) -> str:
    g = summary.grid(view, "org", S["domains"], S["types"])
    head1 = '<tr><th class="row"></th>' + "".join(
        f'<th colspan="{len(S["types"])}">{e(d)}</th>' for d in S["domains"]) + "</tr>"
    head2 = '<tr><th class="row"></th>' + "".join(f"<th>{e(t)}</th>" for _ in S["domains"] for t in S["types"]) + "</tr>"
    body = []
    for org in sorted(view["org"].dropna().unique()):
        cells = [f'<th class="row">{e(org)}</th>']
        for d in S["domains"]:
            for t in S["types"]:
                hit = g[(g["org"] == org) & (g["domain"] == d) & (g["type"] == t)]
                c = hit.iloc[0] if len(hit) else pd.Series(dtype=int)
                w = summary.worst(c)
                parts = [f'<span class="{k}">{ICON[k]}&#8239;{int(c[k])}</span>'
                         for k in GRID_STATUSES if len(c) and c.get(k, 0)]
                if len(c) and c.get("stale", 0):
                    parts.append(f'<span class="muted">◷{int(c["stale"])}</span>')
                cls = "missing" if w in ("missing", "closed", "empty") else ""
                cells.append(f'<td class="{cls}" style="background:{TINT[w]}">'
                             f'{" ".join(parts) or "<span class=muted>–</span>"}</td>')
        body.append(f'<tr data-org="{e(org)}">' + "".join(cells) + "</tr>")
    return f'<table class="qh">{head1}{head2}{"".join(body)}</table>'


def _figures(x: pd.Series, observations: pd.DataFrame, peers: pd.DataFrame, C: dict) -> list[str]:
    """The same charts as the app's Indicator detail tab, as HTML fragments."""
    series = observations[(observations["org_code"] == x["org_code"]) & (observations["site"] == x["site"]) &
                          (observations["indicator_id"] == x["indicator_id"])].sort_values("period_end")
    nd, ld = x["national_detail"] or {}, x["local_detail"] or {}
    figs = []
    if x["national_method"] == "funnel_proportion" and "p0" in nd:
        pool = peers[(peers["indicator_id"] == x["indicator_id"]) & (peers["period_end"] == x["period_end"])]
        if len(pool):
            figs.append(charts.funnel(nd, pool, x["org_code"], x["org"], C))
    if "values" in ld:
        dates = list(series.dropna(subset=["value"])["period_end"])
        if len(dates) == len(ld["values"]):
            figs.append(charts.control_chart(dates, ld, x["local_method"], C, x["polarity"], x["unit"]))
    if len(series) > 1 and series["comparator_value"].notna().any():
        figs.append(charts.trend(series, C, x["unit"]))
    return [pio.to_html(f, include_plotlyjs=False, full_html=False, config={"displaylogo": False,
                                                                           "responsive": True}) for f in figs]


def _result_html(x: pd.Series, observations, peers, C, with_charts: bool) -> str:
    status = x["status"]
    figs = _figures(x, observations, peers, C) if with_charts else []
    facts = [f"<b>{e(x['org'])}</b>{' · ' + e(x['site']) if x['site'] else ''} · {e(x['domain'])} · "
             f"{e(x['type'])} · {e(x['service'])}",
             f"National position: <b>{e(x['national_state'] or '–')}</b> ({e(x['national_method'])}) · "
             f"Local change: <b>{e(x['local_state'] or '–')}</b> ({e(x['local_method'])})"]
    reason = (x["local_detail"] or {}).get("reason")
    if reason:
        facts.append(f"Local change: {e(reason)}.")
    if x["published_band"]:
        facts.append(f"Published judgement: {e(x['published_band'])}")
    if x["stale"]:
        facts.append(f'<span class="muted">◷ Out of date: latest period ends {x["period_end"]:%d %b %Y}.</span>')
    src = (f'<a href="{e(x["source_url"])}">{e(x["source"])}</a>' if x["source_url"] else e(x["source"]))
    facts.append(f'<span class="muted">Source: {src}</span>')
    body = "<br>".join(facts)
    if figs:
        body += '<div class="charts">' + "".join(f"<div>{f}</div>" for f in figs) + "</div>"
    elif with_charts:
        body += '<p class="muted">No chart: this result has no time series or national comparison to draw.</p>'
    return (f'<details class="res st-{e(status)}" data-org="{e(x["org"])}" data-status="{e(status)}" '
            f'data-domain="{e(x["domain"])}">'
            f'<summary><span class="{e(status)}">{ICON.get(status, "")} {LABEL.get(status, status)}</span>'
            f'<span>{e(x["org"])}</span><span>{e(x["name"])}</span>'
            f'<span>{fmt_value(x["value"], x["unit"])}</span><span class="muted">{e(x["period_label"])}</span></summary>'
            f'<div class="body">{body}</div></details>')


SCRIPT = """
function applyFilters() {
  const org = document.getElementById('f-org').value;
  const dom = document.getElementById('f-domain').value;
  const statuses = [...document.querySelectorAll('.f-status:checked')].map(c => c.value);
  const text = document.getElementById('f-text').value.toLowerCase();
  document.querySelectorAll('table.qh tr[data-org]').forEach(r => {
    r.style.display = (!org || r.dataset.org === org) ? '' : 'none';
  });
  let shown = 0;
  document.querySelectorAll('details.res').forEach(d => {
    const ok = (!org || d.dataset.org === org) && (!dom || d.dataset.domain === dom)
      && statuses.includes(d.dataset.status)
      && (!text || d.querySelector('summary').textContent.toLowerCase().includes(text));
    d.style.display = ok ? '' : 'none'; if (ok) shown++;
  });
  document.getElementById('n-shown').textContent = shown;
}
document.querySelectorAll('select, input').forEach(el => el.addEventListener('input', applyFilters));
document.querySelectorAll('details.res').forEach(d => d.addEventListener('toggle', () => {
  if (d.open) d.querySelectorAll('.js-plotly-plot').forEach(p => Plotly.Plots.resize(p));
}));
applyFilters();
"""


def build(results, title: str | None = None, charts_for: tuple[str, ...] = ("adverse", "watch", "unassessed", "ok"),
          include_missing: bool = True) -> str:
    """Return the report as one HTML string. ``charts_for``: statuses whose results get charts."""
    ctx, signals = results.ctx, results.signals
    S, C = ctx.settings, ctx.settings["colours"]
    view = signals[signals["status"] != "closed"]
    if not include_missing:
        view = view[view["status"] != "missing"]
    scored = view[view["status"].isin(["adverse", "watch", "ok", "unassessed"])]
    fams = summary.families(view, ctx.catalogue, S.get("headline_exclude_families", []))

    metrics = [("Organisations", view["org"].nunique()),
               ("▲ Adverse signals", int((scored["status"] == "adverse").sum())),
               ("● Watch signals", int((scored["status"] == "watch").sum())),
               ("Families flagging", f"{(fams['state'] == 'flagging').sum()} / {len(fams)}"),
               ("Families unknown", f"{(fams['state'] == 'unknown').sum()} / {len(fams)}")]
    metrics_html = "".join(f'<div class="metric"><b>{e(v)}</b><span>{e(k)}</span></div>' for k, v in metrics)
    key = "".join(f'<span class="{k}">{ICON[k]} {LABEL[k]}</span>' for k in GRID_STATUSES) + \
        '<span class="muted">◷ out of date</span>'

    listed = view[view["status"] != "missing"]
    listed = listed.assign(_o=listed["status"].map(ORDER)).sort_values(["_o", "org", "domain", "name"])
    results_html = "".join(_result_html(x, results.observations, results.peers, C, x["status"] in charts_for)
                           for _, x in listed.iterrows())

    orgs = "".join(f'<option value="{e(o)}">{e(o)}</option>' for o in sorted(view["org"].dropna().unique()))
    doms = "".join(f'<option value="{e(d)}">{e(d)}</option>' for d in S["domains"])
    status_boxes = "".join(
        f'<label><input type="checkbox" class="f-status" value="{k}" {"checked" if k in ("adverse", "watch") else ""}>'
        f' <span class="{k}">{ICON[k]} {LABEL[k]}</span></label>'
        for k in ["adverse", "watch", "unassessed", "ok", "context"])
    stamp = datetime.now().strftime("%d %b %Y %H:%M")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title or S['title'])}</title>
<script type="text/javascript">{get_plotlyjs()}</script>
<style>{_css(C)}</style></head>
<body>
<header><h1>{e(title or S['title'])}</h1>
<p>{e(S['area_name'])} · data as of {ctx.as_of:%d %b %Y} · report generated {stamp}</p></header>
<main>
<div class="bar"><label>Organisation <select id="f-org"><option value="">All</option>{orgs}</select></label></div>
<div class="metrics">{metrics_html}</div>

<h2>Quality matrix</h2>
<div class="key">{key}</div>
{_grid_html(view, S)}
<p class="muted">{e(COMBINE_NOTE)} Missing: a catalogue measure expected for this kind of organisation with no data
loaded. The headline counts cover all organisations; the organisation filter changes the matrix and the list.</p>

<h2>Results</h2>
<div class="bar">
<label>Domain <select id="f-domain"><option value="">All</option>{doms}</select></label>
{status_boxes}
<label>Search <input id="f-text" type="search" placeholder="indicator or organisation"></label>
</div>
<p class="muted"><span id="n-shown"></span> results shown. Click a result to see its charts.</p>
{results_html}
</main>
<footer>Built from the same data and rules as the Quality horizon dashboard. Methods: funnel plots against all providers
in the data, and NHS England Making Data Count SPC rules for local change. A snapshot: it does not update.</footer>
<script>{SCRIPT}</script>
</body></html>"""


def write(results, path: str | Path, **kwargs) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build(results, **kwargs), encoding="utf-8")
    return path
