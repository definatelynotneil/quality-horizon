"""Plotly charts for the indicator detail view."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from qhorizon.signals.methods import funnel_curves

INK, MUTED, GRID = "#2B2B2B", "#6B6B6B", "#E6E6E6"


def _layout(fig, title, yfmt=None, colours=None, xtitle=None, ytitle=None, height=340):
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=INK)), template="simple_white", height=height,
        margin=dict(l=50, r=20, t=50, b=40), hovermode="closest", showlegend=True,
        legend=dict(orientation="h", y=-0.2 if height >= 340 else -0.32, font=dict(size=11, color=MUTED)),
        font=dict(color=INK),
    )
    fig.update_xaxes(showgrid=False, title=xtitle, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, title=ytitle, tickformat=yfmt, linecolor=GRID)
    return fig


def funnel(detail: dict, peers: pd.DataFrame, target_code: str, target_label: str, colours: dict,
           target: tuple[float, float] | None = None, height: int = 340, title: str | None = None) -> go.Figure:
    """Funnel plot. ``target`` = (numerator, denominator) when the national test pooled periods;
    otherwise the target point is taken from ``peers``. Handles proportions and rates."""
    rate = detail.get("kind") == "rate"
    per = detail.get("per", 1) if rate else 1
    pts = peers.assign(rate=peers["numerator"] / peers["denominator"] * per)
    curves = funnel_curves(detail, pts["denominator"].max() * 1.05)
    fig = go.Figure()
    for col, name, dash in [("outer", "99.8% limits", "solid"), ("inner", "95% limits", "dot")]:
        for side in ("lo", "hi"):
            fig.add_trace(go.Scatter(x=curves["n"], y=curves[f"{col}_{side}"], mode="lines", name=name,
                                     line=dict(color=MUTED, width=1.5, dash=dash), hoverinfo="skip",
                                     showlegend=side == "lo"))
    fig.add_hline(y=detail["p0"], line=dict(color=INK, width=1), annotation_text="England",
                  annotation_font_color=MUTED)
    others = pts[pts["org_code"] != target_code]
    fig.add_trace(go.Scatter(
        x=others["denominator"], y=others["rate"], mode="markers", name="Other providers",
        marker=dict(size=8, color="#B9B9B9", line=dict(color="white", width=1)),
        customdata=others[["org_name", "numerator"]],
        hovertemplate="%{customdata[0]}<br>%{customdata[1]:,.0f} of %{x:,.0f} (%{y:" + (".1f" if rate else ".1%")
                      + "})<extra></extra>"))
    me = pts[pts["org_code"] == target_code]
    if target is not None and target[1]:
        me = pd.DataFrame({"denominator": [target[1]], "rate": [target[0] / target[1] * per]})
    fig.add_trace(go.Scatter(
        x=me["denominator"], y=me["rate"], mode="markers+text", name=target_label, text=[target_label] * len(me),
        textposition="top center", marker=dict(size=13, color=colours["heading"], line=dict(color="white", width=2)),
        hovertemplate=target_label + "<br>%{x:,.0f}, %{y:" + (".1f" if rate else ".1%") + "}<extra></extra>"))
    return _layout(fig, title or "Position against England providers (latest month)", None if rate else ".0%",
                   colours, "Denominator", f"per {per:,.0f}" if rate else None, height)


def control_chart(dates, detail: dict, method: str, colours: dict, polarity: str, unit: str,
                  height: int = 340) -> go.Figure:
    yfmt = ".0%" if unit == "proportion" else None
    vals, lo, hi = detail["values"], detail["lower"], detail["upper"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=dates, y=hi, mode="lines", name="Control limits", line=dict(color=MUTED, width=1.5,
                             dash="dash", shape="hvh"), hovertemplate="Upper %{y:.3}<extra></extra>"))
    fig.add_trace(go.Scatter(x=dates, y=lo, mode="lines", name="Control limits", showlegend=False,
                             line=dict(color=MUTED, width=1.5, dash="dash", shape="hvh"),
                             hovertemplate="Lower %{y:.3}<extra></extra>"))
    fig.add_trace(go.Scatter(x=dates, y=[detail["centre"]] * len(dates), mode="lines", name="Centre line",
                             line=dict(color=INK, width=1), hoverinfo="skip"))
    palette = {"concern": colours["adverse"], "improvement": colours["favourable"]}
    colour = [palette.get(lbl, colours["heading"]) for lbl in detail.get("point_labels", ["common"] * len(vals))]
    fig.add_trace(go.Scatter(x=dates, y=vals, mode="lines+markers", name="Value",
                             line=dict(color=colours["heading"], width=2),
                             marker=dict(size=8, color=colour, line=dict(color="white", width=1.5)),
                             hovertemplate="%{x|%b %Y}: %{y:" + (".1%" if yfmt else ".3") + "}<extra></extra>"))
    b = detail.get("baseline_points", len(dates))
    if b < len(dates):
        fig.add_vline(x=dates[b - 1] + (dates[b] - dates[b - 1]) / 2, line=dict(color=MUTED, dash="dot", width=1),
                      annotation_text="end of baseline", annotation_font_color=MUTED)
    title = "Local change: Laney p′ chart" if method == "laney_p" else "Local change: XmR chart"
    return _layout(fig, title, yfmt, colours, height=height)


def trend(series: pd.DataFrame, colours: dict, unit: str, height: int = 340) -> go.Figure:
    yfmt = ".0%" if unit == "proportion" else None
    fig = go.Figure()
    if series["comparator_value"].notna().any():
        fig.add_trace(go.Scatter(x=series["period_end"], y=series["comparator_value"], mode="lines",
                                 name=series["comparator_label"].iloc[-1] or "Comparator",
                                 line=dict(color=MUTED, width=2)))
    fig.add_trace(go.Scatter(x=series["period_end"], y=series["value"], mode="lines+markers", name="Organisation",
                             line=dict(color=colours["heading"], width=2), marker=dict(size=8)))
    return _layout(fig, "Trend", yfmt, colours, height=height)


def comparison_strip(same: pd.DataFrame, me_index, colours: dict, unit: str, polarity: str,
                     comparator: float | None = None, comparator_label: str = "", height: int = 200) -> go.Figure:
    """One published value per organisation or site: this one against the comparator and the
    other local organisations or sites with the same indicator. ``same`` is signal rows."""
    fmt = ".1%" if unit == "proportion" else ".2f"
    status_col = {"adverse": colours["adverse"], "watch": colours["watch"], "ok": colours["favourable"]}
    pts = same.dropna(subset=["value"]).copy()
    pts["label"] = pts["org"] + pts["site"].map(lambda s: f" · {s}" if s else "")
    fig = go.Figure()
    if comparator is not None and not pd.isna(comparator):
        fig.add_vline(x=comparator, line=dict(color=INK, width=1.5), annotation_text=comparator_label or "Comparator",
                      annotation_position="top", annotation_font_color=MUTED)
    others = pts[pts.index != me_index]
    if len(others):
        fig.add_trace(go.Scatter(
            x=others["value"], y=others["label"], mode="markers", name="Other local organisations or sites",
            marker=dict(size=11, color="#B9B9B9", line=dict(color="white", width=1)),
            hovertemplate="%{y}: %{x:" + fmt + "}<extra></extra>"))
    me = pts[pts.index == me_index]
    if len(me):
        fig.add_trace(go.Scatter(
            x=me["value"], y=me["label"], mode="markers", name="This one",
            marker=dict(size=15, color=status_col.get(me["status"].iloc[0], colours["primary"]),
                        line=dict(color="white", width=2)),
            hovertemplate="%{y}: %{x:" + fmt + "}<extra></extra>"))
    better = {"lower_is_better": "← better", "higher_is_better": "better →"}.get(polarity, "")
    fig = _layout(fig, "Compared with " + (comparator_label if comparator_label else "the comparator")
                  + " and other local sites" if comparator is not None and not pd.isna(comparator)
                  else "Compared with other local organisations or sites", ".0%" if unit == "proportion" else None,
                  colours, better or None, None, max(height, 110 + 28 * len(pts)))
    fig.update_yaxes(gridcolor="rgba(0,0,0,0)", autorange="reversed", automargin=True)
    fig.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=False, tickformat=".0%" if unit == "proportion" else None)
    fig.update_layout(showlegend=False, margin=dict(l=10, r=20, t=50, b=40))
    return fig


def _fade(hex_colour: str, alpha: float) -> str:
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


# Trace order for signal_trend; the Signal trends click-through maps a clicked trace back to its status.
TREND_TRACES = [("adverse", True), ("adverse", False), ("watch", True), ("watch", False)]


def trend_legend_html(colours: dict, statuses: list[str], split: bool) -> str:
    """One legend for every Signal trends chart: colour = status, hatching = carried forward."""
    items = []
    for st_ in statuses:
        c = colours[st_ if st_ == "adverse" else "watch"]
        name = {"adverse": "Adverse", "watch": "Watch"}[st_]
        solid = f'<i style="background:{c};border:1px solid {c}"></i>'
        items.append(f"<span>{solid}{name}{' · new data this month' if split else ''}</span>")
        if split:
            hatch = (f'<i style="border:1px solid {c};background:repeating-linear-gradient(135deg,{c} 0 2px,'
                     f'{_fade(c, 0.18)} 2px 5px)"></i>')
            items.append(f"<span>{hatch}{name} · carried over, no update</span>")
    return ('<div style="display:flex;flex-wrap:wrap;gap:6px 22px;font-size:.88rem;margin:.2rem 0 .6rem">'
            + "".join(items).replace("<i ", '<i class="tl" ') + "</div>"
            '<style>i.tl{display:inline-block;width:14px;height:14px;margin-right:6px;vertical-align:-2px;'
            "border-radius:2px}</style>")


def signal_trend(counts: pd.DataFrame, colours: dict, statuses: list[str], split: bool, title: str,
                 height: int = 260) -> go.Figure:
    """Monthly stacked columns of signals for one service. Solid = result updated that month,
    faded = unchanged since the month before. ``counts`` is a history.monthly_counts slice."""
    names = {"adverse": "Adverse", "watch": "Watch"}
    base = {"adverse": colours["adverse"], "watch": colours["watch"]}
    fig = go.Figure()
    for status, upd in TREND_TRACES:
        show = status in statuses and (split or upd)
        y = (counts[f"{status}_updated"] if upd else counts[f"{status}_unchanged"]) if split else counts[status]
        label = names[status] + ((" · updated" if upd else " · unchanged") if split else "")
        hatched = split and not upd
        fig.add_trace(go.Bar(
            x=counts["month"], y=y if show else [0] * len(counts), name=label, visible=True if show else False,
            marker=dict(color=_fade(base[status], 0.18) if hatched else base[status],
                        line=dict(color=base[status], width=1),
                        pattern=dict(shape="/", fgcolor=base[status], size=5, solidity=0.35) if hatched else None),
            customdata=counts[["results", "updated"]],
            hovertemplate="%{x|%b %Y}: %{y} " + label.lower()
                          + "<br>%{customdata[1]} of %{customdata[0]} results updated this month<extra></extra>"))
    fig.update_layout(barmode="stack", bargap=0.15, clickmode="event+select")
    fig = _layout(fig, title, None, colours, None, "Signals", height)
    fig.update_xaxes(tickformat="%b %y", dtick="M3")
    fig.update_yaxes(rangemode="tozero", dtick=max(1, int(counts[[s for s in statuses]].sum(axis=1).max() // 4) or 1)
                     if statuses else None)
    fig.update_layout(showlegend=False, margin=dict(l=45, r=10, t=45, b=30))
    return fig


def updates_chart(counts: pd.DataFrame, colours: dict, height: int = 170) -> go.Figure:
    """All results each month: updated vs unchanged since the month before."""
    fig = go.Figure()
    fig.add_trace(go.Bar(x=counts["month"], y=counts["updated"], name="Updated this month",
                         marker_color=INK, hovertemplate="%{x|%b %Y}: %{y} updated<extra></extra>"))
    fig.add_trace(go.Bar(x=counts["month"], y=counts["results"] - counts["updated"], name="Unchanged",
                         marker_color="#C9C9C9", hovertemplate="%{x|%b %Y}: %{y} unchanged<extra></extra>"))
    fig.update_layout(barmode="stack", bargap=0.15)
    fig = _layout(fig, "Results with new data each month", None, colours, None, "Results", height)
    fig.update_xaxes(tickformat="%b %y", dtick="M3")
    return fig


def _fmt_reading(v, unit) -> str:
    if v is None or pd.isna(v):
        return "–"
    if unit == "proportion":
        return f"{v:.1%}"
    if unit == "score":
        return f"{v:.1f}/10"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def signal_blocks(rows: pd.DataFrame, months: list, colours: dict, statuses: list[str], split: bool, title: str,
                  block_px: int = 8) -> tuple[go.Figure, list[list[dict]]]:
    """One block per indicator signal per month, stacked adverse first. Solid = new data that
    month; hatched = carried over with no update. ``rows`` is a history slice. Returns the figure
    and, per trace, the row keys of its points (for click-through)."""
    base = {"adverse": colours["adverse"], "watch": colours["watch"]}
    x = rows[rows["status"].isin(statuses)].copy()
    rank = {s: i for i, s in enumerate(["adverse", "watch"])}
    x = x.assign(_r=x["status"].map(rank), _u=~x["updated"]).sort_values(["month", "_r", "_u", "name"])
    x["pos"] = x.groupby("month").cumcount()
    since = (x.sort_values("month").groupby(["org_code", "site", "indicator_id", "period_end"])["month"]
             .transform("min"))
    x["since"] = since
    fig, keys = go.Figure(), []
    for status, upd in TREND_TRACES:
        if status not in statuses:
            fig.add_trace(go.Bar(x=[], y=[], visible=False))
            keys.append([])
            continue
        t = x[(x["status"] == status) & ((x["updated"] == upd) if split else upd)]
        hatched = split and not upd
        where = t["org"] + t["site"].map(lambda s: f" · {s}" if s else "") + " · " + t["service"]
        what = [f"{'New data' if u else 'Carried over since ' + format(sn, '%b %Y')}"
                for u, sn in zip(t["updated"], t["since"])]
        text = [f"<b>{n}</b><br>{w}<br>{status.capitalize()} at {m:%b %Y} · {d}<br>Latest: {_fmt_reading(v, un)} "
                f"({pl})<br>{wh}<br><i>Click for the single indicator view</i>"
                for n, w, m, d, v, un, pl, wh in zip(t["name"], where, t["month"], t["domain"], t["value"],
                                                     t["unit"], t["period_label"], what)]
        fig.add_trace(go.Bar(
            x=t["month"], y=[0.86] * len(t), base=t["pos"] + 0.07, width=20 * 24 * 3600 * 1000,
            marker=dict(color=_fade(base[status], 0.18) if hatched else base[status],
                        line=dict(color=base[status], width=1),
                        pattern=dict(shape="/", fgcolor=base[status], size=4, solidity=0.35) if hatched else None),
            hovertext=text, hovertemplate="%{hovertext}<extra></extra>", name=status))
        keys.append(t[["org_code", "site", "indicator_id"]].to_dict("records"))
    top = max(1, int(x["pos"].max()) + 1 if len(x) else 1)
    fig = _layout(fig, title, None, colours, None, None, 70 + block_px * top + 30)
    fig.update_layout(barmode="overlay", showlegend=False, margin=dict(l=20, r=10, t=48, b=26),
                      clickmode="event+select")
    fig.update_xaxes(tickformat="%b %y", dtick="M3", range=[months[0] - pd.Timedelta(days=20),
                                                             months[-1] + pd.Timedelta(days=20)])
    fig.update_yaxes(visible=False, range=[0, top], fixedrange=True)
    return fig, keys
