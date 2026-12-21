"""Indicator charts: the click-through from Overview to one chart per indicator.

A click on an Overview cell (or row label) opens this view with default filters for
that cell. Everything here is plain pandas so it can be tested without Streamlit; the
widgets live in streamlit_app.py and are bound to URL query parameters (``dd_*``), so a
click-through is just a link and any filtered view can be shared as a URL.
"""
from __future__ import annotations

import html
from urllib.parse import urlencode

import pandas as pd

from qhorizon.signals import engine

# Order used for "adverse first". Watch next, then results with data but no judgement,
# then within limits. Missing/closed have no data, so they never get a chart.
STATUS_ORDER = ["adverse", "watch", "unassessed", "ok", "context", "missing", "closed"]
STATUS_LABEL = {"adverse": "Adverse", "watch": "Watch", "unassessed": "Unassessed", "ok": "Within limits",
                "context": "Context", "missing": "Missing", "closed": "Closed data"}
STATUS_ICON = {"adverse": "▲", "watch": "●", "ok": "✓", "unassessed": "?", "missing": "○", "closed": "⊘",
               "context": "·"}
CHARTED = ["adverse", "watch", "unassessed", "ok", "context"]   # statuses that have data to chart
DEFAULT_STATUSES = ["adverse", "watch", "unassessed", "ok"]     # what an Overview cell counts, minus missing

SORTS = {
    "status_domain": "Adverse first, then domain",
    "domain_status": "Domain, then adverse first",
    "org_status": "Organisation, then adverse first",
    "service_status": "Service (organisation · area), then adverse first",
    "recent": "Most recent data first",
    "name": "Indicator name A–Z",
}
DEFAULT_SORT = "status_domain"

CHARTS = {"spc": "SPC chart", "funnel": "Funnel plot", "trend": "Trend line only", "none": "Latest value only"}
RAISED_BY = {"national": "National position", "local": "Local change (SPC)", "none": "No signal"}
STALE = {"include": "Include", "hide": "Hide", "only": "Only out of date"}
LIMITS = [10, 25, 50, 100, 0]   # 0 = all

# URL keys for each drill-down filter. The Overview link sets only the first four,
# so everything else falls back to its default.
KEYS = {"org": "dd_org", "service": "dd_service", "domain": "dd_domain", "type": "dd_type",
        "status": "dd_status", "raised_by": "dd_raised", "chart": "dd_chart", "stale": "dd_stale",
        "search": "dd_q", "sort": "dd_sort", "limit": "dd_n"}


def chart_kind(row) -> str:
    """The main chart available for an indicator result."""
    ld = row.get("local_detail") if hasattr(row, "get") else None
    if row.get("local_method") in ("laney_p", "xmr") and isinstance(ld, dict) and "values" in ld:
        return "spc"
    if row.get("national_method") in ("funnel_proportion", "funnel_rate") and \
            isinstance(row.get("national_detail"), dict) and "p0" in row["national_detail"]:
        return "funnel"
    if (row.get("points") or 0) > 1:
        return "trend"
    return "none"


def raised_by(row) -> str:
    """What raised the status (see engine.combine): national position, local SPC, or nothing."""
    if row.get("national_state") in ("adverse", "watch"):
        return "national"
    if row.get("local_state") == "deteriorating":
        return "local"
    return "none"


def annotate(signals: pd.DataFrame) -> pd.DataFrame:
    """Add the derived columns the filters and sorts need."""
    s = signals.copy()
    has_data = s["status"].isin(CHARTED)
    s["chart"] = [chart_kind(r) if d else "" for r, d in zip(s.to_dict("records"), has_data)]
    s["raised_by"] = [raised_by(r) if d else "" for r, d in zip(s.to_dict("records"), has_data)]
    return s


def apply_filters(s: pd.DataFrame, f: dict) -> pd.DataFrame:
    """``f`` holds the widget values. An empty list means no restriction."""
    for col, key in [("org", "org"), ("service", "service"), ("domain", "domain"), ("type", "type"),
                     ("status", "status"), ("raised_by", "raised_by"), ("chart", "chart")]:
        if f.get(key):
            s = s[s[col].isin(f[key])]
    stale = s["stale"].fillna(False).astype(bool)
    if f.get("stale") == "hide":
        s = s[~stale]
    elif f.get("stale") == "only":
        s = s[stale]
    q = (f.get("search") or "").strip().lower()
    if q:
        hay = (s["name"].fillna("") + " " + s["org"].fillna("") + " " + s["site"].fillna("") + " "
               + s["service"].fillna("")).str.lower()
        s = s[hay.str.contains(q, regex=False)]
    return s


def sort(s: pd.DataFrame, how: str, domains: list[str], types: list[str]) -> pd.DataFrame:
    rank = {k: i for i, k in enumerate(STATUS_ORDER)}
    s = s.assign(_status=s["status"].map(rank).fillna(len(rank)),
                 _domain=s["domain"].map({d: i for i, d in enumerate(domains)}).fillna(len(domains)),
                 _type=s["type"].map({t: i for i, t in enumerate(types)}).fillna(len(types)),
                 _name=s["name"].str.lower(), _date=pd.to_datetime(s["period_end"]))
    keys = {
        "status_domain": ["_status", "_domain", "_type", "org", "_name"],
        "domain_status": ["_domain", "_status", "_type", "org", "_name"],
        "org_status": ["org", "_status", "_domain", "_type", "_name"],
        "service_status": ["service_unit", "_status", "_domain", "_type", "_name"],
        "recent": ["_date", "_status", "_domain", "_name"],
        "name": ["_name", "org", "site"],
    }[how]
    asc = [k != "_date" for k in keys]
    out = s.sort_values(keys, ascending=asc, na_position="last", kind="stable")
    return out.drop(columns=["_status", "_domain", "_type", "_name", "_date"])


def group_label(row, how: str) -> str:
    """Section heading for a card, taken from the first two sort keys, so the domain is always visible."""
    st = f"{STATUS_ICON.get(row['status'], '')} {STATUS_LABEL.get(row['status'], row['status'])}"
    return {
        "status_domain": f"{st} · {row['domain']}",
        "domain_status": f"{row['domain']} · {st}",
        "org_status": f"{row['org']} · {st}",
        "service_status": f"{row['service_unit']} · {st}",
    }.get(how, "")


def cell_filters(row_col: str, row_value, domain: str | None, type_: str | None,
                 organisations: pd.DataFrame | None = None, sidebar_service: str = "All") -> dict:
    """Default drill-down filters for one Overview cell (domain/type None = whole row)."""
    f: dict[str, list] = {}
    if row_col == "org":
        f["org"] = [row_value]
    elif row_col == "service":
        f["service"] = [row_value]
    elif row_col == "service_unit":
        org, _, area = str(row_value).partition(" · ")
        f["org"], f["service"] = [org], [area]
    elif row_col == "icb" and organisations is not None:
        f["org"] = organisations.loc[organisations["icb_name"] == row_value, "short_name"].tolist()
    if sidebar_service and sidebar_service != "All" and row_col not in ("service", "service_unit"):
        f["service"] = [sidebar_service]
    if domain:
        f["domain"] = [domain]
    if type_:
        f["type"] = [type_]
    return f


def link(keep: list[tuple[str, str]], tab: str, filters: dict) -> str:
    """Relative URL that opens ``tab`` with ``filters``. ``keep`` carries the sidebar's own
    query parameters so the sidebar is unchanged after the click."""
    pairs = [(k, v) for k, v in keep if k != "tab" and not k.startswith("dd_")]
    pairs.append(("tab", tab))
    for key, values in filters.items():
        pairs += [(KEYS[key], str(v)) for v in values]
    return "?" + urlencode(pairs)


def why(row) -> str:
    """One line on what the statistics say, in plain words."""
    nd, ld = row.get("national_detail") or {}, row.get("local_detail") or {}
    parts = []
    nm, ns = row.get("national_method"), row.get("national_state")
    if nm in ("funnel_proportion", "funnel_rate") and "p0" in nd:
        where = {"adverse": "outside the 99.8% limits, worse", "watch": "outside the 95% limits, worse",
                 "favourable": "outside the 99.8% limits, better"}.get(ns, ns)
        eng = f"{nd['p0']:.1f} per {int(nd['per']):,}" if nd.get("kind") == "rate" else f"{nd['p0']:.1%}"
        parts.append(f"National: {where} than England ({eng})" if ns != "within"
                     else f"National: within the limits around England ({eng})")
    elif nm == "published_band" and nd.get("band"):
        parts.append(f"National: published as “{nd['band']}”")
    elif nm == "registry_limits" and nd.get("band"):
        parts.append(f"National: registry says “{nd['band']}”")
    elif nm == "comparator_gap" and "relative_gap" in nd:
        parts.append(f"National: {nd['relative_gap']:+.0%} against the comparator "
                     f"(watch beyond {nd.get('tolerance', 0):.0%})")
    elif nm and nm != "none":
        parts.append(f"National: {ns or 'not assessed'}")
    lm, ls = row.get("local_method"), row.get("local_state")
    if lm in ("laney_p", "xmr"):
        if "values" in ld:
            rules = [k.replace("_", " ") for k, v in (ld.get("rules") or {}).items() if v and v[-1]]
            parts.append(f"Local SPC: {ls}" + (f" ({', '.join(rules)} at the latest point)" if rules else ""))
        else:
            parts.append(f"Local SPC: not assessed ({ld.get('reason', 'too few points')})")
    return ". ".join(p[0].upper() + p[1:] for p in parts if p) + ("." if parts else "")


def card_header(row, colours: dict, detail_href: str, fmt) -> str:
    status = row["status"]
    pal = {"adverse": colours["adverse"], "watch": colours["watch"], "ok": colours["favourable"]}
    chip_bg = pal.get(status, colours["primary"])
    chip_fg = "#2B2B2B" if status == "watch" else "#FFFFFF"
    where = html.escape(row["org"] + (f" · {row['site']}" if row.get("site") else ""))
    stale = (f'<span class="dd-stale">◷ out of date ({int(row["age_days"])} days)</span>'
             if bool(row.get("stale")) else "")
    value = fmt(row.get("value"), row.get("unit"))
    return (
        f'<div class="dd-card-head">'
        f'<div class="dd-domain">{html.escape(str(row["domain"]).upper())}</div>'
        f'<div class="dd-main"><div class="dd-title">{html.escape(row["name"])}</div>'
        f'<div class="dd-meta">{where} · {html.escape(str(row["type"]))} · {html.escape(str(row["service"]))} · '
        f'latest {html.escape(str(row.get("period_label") or "–"))}: <b>{html.escape(value)}</b> {stale}</div>'
        f'<div class="dd-why">{html.escape(why(row))}</div></div>'
        f'<div class="dd-side"><span class="dd-chip" style="background:{chip_bg};color:{chip_fg}">'
        f'{STATUS_ICON.get(status, "")} {html.escape(STATUS_LABEL.get(status, status))}</span>'
        f'<a class="dd-open" href="{html.escape(detail_href)}" target="_self">Open in Single indicator view</a></div>'
        f'</div>')


def css(colours: dict) -> str:
    return f"""
.dd-group{{margin:1.2rem 0 .3rem;padding:4px 0;border-bottom:2px solid #2F2F2F;font-weight:700;font-size:1.02rem}}
.dd-card-head{{display:flex;gap:12px;align-items:stretch;margin-top:.6rem}}
.dd-domain{{writing-mode:vertical-rl;transform:rotate(180deg);background:#2F2F2F;color:#fff;font-weight:700;
  letter-spacing:.08em;font-size:.72rem;padding:6px 3px;border-radius:4px;text-align:center;min-height:64px}}
.dd-main{{flex:1;min-width:0}}
.dd-title{{font-weight:700;font-size:1rem;color:#2B2B2B}}
.dd-meta{{font-size:.84rem;color:#4A4A4A}}
.dd-why{{font-size:.8rem;color:#6B6B6B;margin-top:2px}}
.dd-side{{display:flex;flex-direction:column;align-items:flex-end;gap:6px;white-space:nowrap}}
.dd-chip{{font-size:.8rem;font-weight:700;padding:2px 10px;border-radius:12px}}
.dd-open{{font-size:.78rem;color:{colours['primary']} !important}}
.dd-stale{{color:#6B6B6B;margin-left:6px}}
.dd-crumb{{font-size:.9rem;margin:.2rem 0 .6rem}} .dd-crumb a{{color:{colours['primary']} !important}}
.dd-defaults td{{padding:2px 10px 2px 0;font-size:.85rem;vertical-align:top}}
"""


def national_pool(row, observations: pd.DataFrame, peers: pd.DataFrame, indicators: pd.DataFrame):
    """Peers and the target point exactly as the national funnel saw them (pooled windows included)."""
    ind = indicators.set_index("id").loc[row["indicator_id"]].to_dict() | {"id": row["indicator_id"]}
    series = observations[(observations["org_code"] == row["org_code"]) & (observations["site"] == row["site"]) &
                          (observations["indicator_id"] == row["indicator_id"])].sort_values("period_end")
    latest = series.iloc[-1]
    pool, k, n = engine.peer_pool(ind, latest, peers, series)
    return pool, k, n
