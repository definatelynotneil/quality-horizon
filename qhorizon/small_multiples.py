"""Overview: the quality matrix as small multiples, one tiny column chart per cell.

Colour is the only legend. Columns always appear in the same order (adverse, watch,
within limits, unassessed, missing), so position backs up colour. Cell backgrounds use
the same tints as the archived table overview, set by the worst status in the cell.
"""
from __future__ import annotations

import html

import pandas as pd

from qhorizon import summary

STATUSES = ["adverse", "watch", "ok", "unassessed", "missing"]
LABELS = {"adverse": "Adverse", "watch": "Watch", "ok": "Within limits", "unassessed": "Unassessed",
          "missing": "Missing", "closed": "Closed data"}
MISSING_FILL = "#F1E4EF"


def palette(colours: dict) -> dict:
    return {"adverse": colours["adverse"], "watch": colours["watch"], "ok": colours["favourable"],
            "unassessed": colours["primary"], "missing": MISSING_FILL, "closed": "#C9C9C9"}


def _swatch(k: str, pal: dict, colours: dict) -> str:
    edge = f";box-shadow:inset 0 0 0 1px {colours['primary']}" if k == "missing" else ""
    return f"background:{pal[k]}{edge}"


def legend_html(colours: dict, include_closed: bool = False) -> str:
    pal = palette(colours)
    keys = STATUSES + (["closed"] if include_closed else [])
    return '<div class="sm-key">' + "".join(
        f'<span><i style="{_swatch(k, pal, colours)}"></i>{LABELS[k]}</span>' for k in keys) + "</div>"


def matrix_html(counts: pd.DataFrame, row_col: str, rows: list, domains: list[str], types: list[str],
                colours: dict, tint: dict, include_closed: bool = False, href=None) -> str:
    """``counts`` is a ``summary.grid`` frame; ``tint`` maps worst status to cell background (as the archived table overview).

    ``href(row_value, domain, type)`` (optional) makes each cell and row label a link; domain and
    type are None for the row label. Used for the click-through to Indicator charts."""
    pal = palette(colours)
    keys = STATUSES + (["closed"] if include_closed else [])
    scale = max(1, int(counts[keys].to_numpy().max())) if len(counts) else 1
    head1 = '<tr><th class="org"></th>' + "".join(f'<th colspan="{len(types)}">{html.escape(d)}</th>' for d in domains) + "</tr>"
    head2 = '<tr><th class="org"></th>' + "".join(f"<th>{html.escape(t)}</th>" for _ in domains for t in types) + "</tr>"
    idx = counts.set_index([row_col, "domain", "type"]) if len(counts) else None
    body = []
    for rv in rows:
        label = html.escape(str(rv))
        if href:
            label = (f'<a class="sm-link" href="{html.escape(href(rv, None, None))}" target="_self" '
                     f'title="Show every indicator for {label}">{label}</a>')
        cells = [f'<th class="org" scope="row">{label}</th>']
        for d in domains:
            for t in types:
                c = idx.loc[(rv, d, t)] if idx is not None and (rv, d, t) in idx.index else pd.Series(dtype=int)
                worst = summary.worst(c)
                if worst == "closed" and not include_closed:
                    worst = "empty"
                cols, tip = [], [f"{rv} · {d} · {t}"]
                for k in keys:
                    n = int(c.get(k, 0))
                    h = 100 * n / scale
                    bar = f'<span class="b" style="height:{h:.1f}%;{_swatch(k, pal, colours)}"></span>' if n else ""
                    cols.append(f'<span class="col"><span class="n{"" if n else " z"}">{n}</span>'
                                f'<span class="track">{bar}</span></span>')
                    tip.append(f"{n} {LABELS[k].lower()}")
                stale = int(c.get("stale", 0))
                if stale:
                    tip.append(f"{stale} out of date")
                foot = f'<div class="stale">{stale} out of date</div>' if stale else '<div class="stale"></div>'
                cls = ' class="gap"' if worst in ("missing", "closed", "empty") else ""
                inner = f'<div class="m">{"".join(cols)}</div>{foot}'
                if href:
                    inner = (f'<a class="sm-cell" href="{html.escape(href(rv, d, t))}" target="_self">{inner}</a>')
                    tip.append("click to see the charts")
                cells.append(f'<td{cls} style="background:{tint[worst]}" title="{html.escape(", ".join(tip))}">'
                             f'{inner}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f'<div class="sm-scroll"><table class="sm">{head1}{head2}{"".join(body)}</table></div>'


def css(colours: dict) -> str:
    """The archived table overview marks cells with nothing assessed with a dashed plum border; do the same here."""
    return CSS + f"table.sm td.gap{{outline:1px dashed {colours['primary']};outline-offset:-1px}}"


CSS = """
.sm-key{display:flex;flex-wrap:wrap;gap:6px 22px;font-size:.88rem;margin:.2rem 0 .8rem}
.sm-key span{display:flex;align-items:center;gap:6px}
.sm-key i{display:inline-block;width:10px;height:16px;border-radius:3px 3px 0 0}
.sm-scroll{overflow-x:auto}
table.sm{border-collapse:separate;border-spacing:3px;width:100%;min-width:900px;table-layout:fixed}
table.sm th{background:#2F2F2F;color:#fff;font-weight:600;font-size:.8rem;padding:5px 6px;text-align:center}
table.sm th.org{background:transparent;color:#2B2B2B;text-align:left;font-size:.85rem;width:150px;padding-left:0}
table.sm td{border-radius:4px;padding:4px 6px 3px;vertical-align:bottom}
table.sm .m{display:flex;justify-content:center;align-items:flex-end;gap:3px}
table.sm .col{display:flex;flex-direction:column;align-items:center;width:16px}
table.sm .track{height:56px;width:12px;position:relative;border-bottom:1px solid #BDBDBD}
table.sm .b{position:absolute;left:0;right:0;bottom:0;border-radius:3px 3px 0 0}
table.sm .n{font-size:.66rem;line-height:.8rem;font-variant-numeric:tabular-nums;color:#2B2B2B}
table.sm .n.z{color:transparent}
table.sm a.sm-cell{display:block;text-decoration:none;color:inherit}
table.sm td:has(a.sm-cell):hover{box-shadow:inset 0 0 0 2px #2F2F2F;cursor:pointer}
table.sm a.sm-link{color:inherit;text-decoration:underline dotted;text-underline-offset:3px}
table.sm .stale{font-size:.68rem;color:#6B6B6B;margin-top:2px;height:.85rem;text-align:center}
"""
