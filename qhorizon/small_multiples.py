"""Overview v2: the quality matrix as small multiples, one tiny bar chart per cell.

Colour is the only legend. "Unassessed" (data loaded, no statistical test could be
applied) and "missing" (an expected public measure with no data loaded) are shown
together as one status, "unknown", because both mean we cannot say how the
organisation is doing on that measure.
"""
from __future__ import annotations

import html

import pandas as pd

# Bars always appear in this order, so position backs up colour.
STATUSES = ["adverse", "watch", "ok", "unknown"]
LABELS = {"adverse": "Adverse", "watch": "Watch", "ok": "Within limits", "unknown": "Unknown",
          "closed": "Closed data"}


def v2_counts(grid: pd.DataFrame, include_closed: bool = False) -> pd.DataFrame:
    """Collapse a ``summary.grid`` frame to the v2 statuses."""
    out = grid.copy()
    out["unknown"] = out["unassessed"] + out["missing"]
    keep = STATUSES + (["closed"] if include_closed else [])
    cols = [c for c in out.columns if c not in ("adverse", "watch", "ok", "unknown", "unassessed", "missing", "closed", "stale")]
    return out[cols + keep + ["unassessed", "missing", "stale"]]


def palette(colours: dict) -> dict:
    return {"adverse": colours["adverse"], "watch": colours["watch"], "ok": colours["favourable"],
            "unknown": colours["primary"], "closed": "#C9C9C9"}


def legend_html(colours: dict, include_closed: bool = False) -> str:
    pal = palette(colours)
    keys = STATUSES + (["closed"] if include_closed else [])
    return '<div class="sm-key">' + "".join(
        f'<span><i style="background:{pal[k]}"></i>{LABELS[k]}</span>' for k in keys) + "</div>"


def matrix_html(counts: pd.DataFrame, row_col: str, rows: list, domains: list[str], types: list[str],
                colours: dict, include_closed: bool = False) -> str:
    pal = palette(colours)
    keys = STATUSES + (["closed"] if include_closed else [])
    scale = max(1, int(counts[keys].to_numpy().max())) if len(counts) else 1
    head1 = '<tr><th class="org"></th>' + "".join(f'<th colspan="{len(types)}">{html.escape(d)}</th>' for d in domains) + "</tr>"
    head2 = '<tr><th class="org"></th>' + "".join(f"<th>{html.escape(t)}</th>" for _ in domains for t in types) + "</tr>"
    idx = counts.set_index([row_col, "domain", "type"]) if len(counts) else None
    body = []
    for rv in rows:
        cells = [f'<th class="org" scope="row">{html.escape(str(rv))}</th>']
        for d in domains:
            for t in types:
                c = idx.loc[(rv, d, t)] if idx is not None and (rv, d, t) in idx.index else None
                bars, tip = [], [f"{rv} · {d} · {t}"]
                for k in keys:
                    n = int(c[k]) if c is not None else 0
                    w = 100 * n / scale
                    bar = f'<span class="b" style="width:{w:.1f}%;background:{pal[k]}"></span>' if n else ""
                    bars.append(f'<span class="track">{bar}</span><span class="n{"" if n else " z"}">{n}</span>')
                    label = f"{n} {LABELS[k].lower()}"
                    if k == "unknown" and c is not None and n:
                        label += f" ({int(c['missing'])} no data, {int(c['unassessed'])} not testable)"
                    tip.append(label)
                stale = int(c["stale"]) if c is not None else 0
                if stale:
                    tip.append(f"{stale} out of date")
                foot = f'<div class="stale">{stale} out of date</div>' if stale else '<div class="stale"></div>'
                cells.append(f'<td title="{html.escape(", ".join(tip))}"><div class="m">{"".join(bars)}</div>{foot}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f'<div class="sm-scroll"><table class="sm">{head1}{head2}{"".join(body)}</table></div>'


CSS = """
.sm-key{display:flex;flex-wrap:wrap;gap:6px 22px;font-size:.88rem;margin:.2rem 0 .8rem}
.sm-key span{display:flex;align-items:center;gap:6px}
.sm-key i{display:inline-block;width:16px;height:10px;border-radius:0 3px 3px 0}
.sm-scroll{overflow-x:auto}
table.sm{border-collapse:separate;border-spacing:3px;width:100%;min-width:900px;table-layout:fixed}
table.sm th{background:#2F2F2F;color:#fff;font-weight:600;font-size:.8rem;padding:5px 6px;text-align:center}
table.sm th.org{background:transparent;color:#2B2B2B;text-align:left;font-size:.85rem;width:150px;padding-left:0}
table.sm td{background:#FAFAFA;border-radius:4px;padding:6px 8px 4px;vertical-align:top}
table.sm .m{display:grid;grid-template-columns:minmax(0,1fr) 22px;gap:2px 4px;align-items:center;
  font-size:.72rem;line-height:.72rem}
table.sm .track{height:9px;position:relative}
table.sm .b{position:absolute;left:0;top:0;bottom:0;border-radius:0 3px 3px 0}
table.sm .n{text-align:right;font-variant-numeric:tabular-nums;color:#2B2B2B}
table.sm .n.z{color:transparent}
table.sm .stale{font-size:.68rem;color:#6B6B6B;margin-top:3px;height:.85rem}
"""
