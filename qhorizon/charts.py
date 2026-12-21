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
