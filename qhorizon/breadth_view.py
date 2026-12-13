"""Charts and tables for the Signal breadth tab."""
from __future__ import annotations

import html

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy.cluster.hierarchy import dendrogram, linkage
from scipy.spatial.distance import squareform

from qhorizon import breadth as B


def verdict(res: dict) -> str:
    """Plain-language comparison with random sets of the same size."""
    if res["placed"] < 2 or pd.isna(res.get("pct_narrower")):
        return "–"
    p = res["pct_narrower"]
    if p <= 0.10:
        return "Narrower than chance"
    if p >= 0.90:
        return "Broader than chance"
    return "About as expected"


def summary_table(results: dict[str, dict]) -> pd.DataFrame:
    rows = []
    for org, r in results.items():
        rows.append({
            "Organisation": org,
            "Signals": r["k"],
            "On the map": r["placed"],
            "Independent (of those on the map)": "–" if pd.isna(r["effective_n"]) else f'{r["effective_n"]:.1f}',
            "Expected by chance": "–" if pd.isna(r.get("null_effective_n")) else f'{r["null_effective_n"]:.1f}',
            "Compared with chance": verdict(r),
            "Stories": len(r["stories"]),
            "Story list": "; ".join(s["story"] for s in r["stories"]),
        })
    return pd.DataFrame(rows).sort_values(["Signals", "Organisation"], ascending=[False, True])


def stories_html(res: dict, colours: dict) -> str:
    if not res["stories"]:
        return '<p class="muted">No signals of this kind.</p>'
    out = []
    for i, s in enumerate(res["stories"], 1):
        items = []
        for _, name, u in s["signals"]:
            if u is None:
                bar = '<span class="muted">not on the map</span>'
            else:
                w = int(round(u * 100))
                bar = (f'<span style="display:inline-block;width:80px;height:8px;background:#EEE;border-radius:4px;'
                       f'vertical-align:middle"><span style="display:block;width:{w}%;height:8px;border-radius:4px;'
                       f'background:{colours["adverse"]}"></span></span> <span class="muted">{w}% unique</span>')
            items.append(f"<li>{html.escape(name)} &nbsp;{bar}</li>")
        if s["basis"] == "data":
            rel = s.get("related") or []
            size = (f'<div class="muted" style="font-size:0.8rem">Related on the map, not signalling here: '
                    f'{html.escape(", ".join(rel))}</div>' if rel else "")
        else:
            size = '<div class="muted" style="font-size:0.8rem">Not on the data map: grouped by catalogue cluster</div>'
        size_after = size
        size = ""
        out.append(f'<div style="border-left:4px solid {colours["adverse"]};padding:4px 10px;margin:6px 0">'
                   f'<b>Story {i}: {html.escape(s["theme"] or "Ungrouped")}</b>{size}<ul style="margin:4px 0">{"".join(items)}</ul>{size_after}</div>')
    return "".join(out)


def tree_figure(corr: pd.DataFrame, names: dict[str, str], signals: list[str], available: list[str],
                cut: float, colours: dict, title: str) -> go.Figure:
    """Average-linkage tree on 1 - r, leaves coloured by this trust's state."""
    d = squareform(np.clip(1 - corr.to_numpy(), 0, 2), checks=False)
    dn = dendrogram(linkage(d, "average"), no_plot=True, labels=list(corr.index), orientation="right")
    fig = go.Figure()
    for ic, dc in zip(dn["icoord"], dn["dcoord"]):
        fig.add_trace(go.Scatter(x=dc, y=ic, mode="lines", line=dict(color="#9A9A9A", width=1.2),
                                 hoverinfo="skip", showlegend=False))
    leaves = dn["ivl"]
    ys = [5 + 10 * i for i in range(len(leaves))]

    def colour(i):
        if i in signals:
            return colours["adverse"]
        if i in available:
            return "#2B2B2B"
        return "#B5B5B5"

    fig.add_trace(go.Scatter(
        x=[0] * len(leaves), y=ys, mode="markers", showlegend=False,
        marker=dict(size=9, color=[colour(i) for i in leaves], line=dict(width=0)),
        hovertext=[names.get(i, i) for i in leaves], hoverinfo="text"))
    fig.add_vline(x=cut, line=dict(color=colours["primary"], dash="dot", width=1))
    fig.update_yaxes(tickvals=ys, ticktext=[("<b>%s</b>" % html.escape(names.get(i, i))) if i in signals
                                            else html.escape(names.get(i, i)) for i in leaves],
                     showgrid=False, zeroline=False)
    fig.update_xaxes(title="1 − r (further right = less related)", range=[-0.03, 1.05], showgrid=False,
                     zeroline=False)
    fig.update_layout(title=dict(text=title, font=dict(size=14)), height=24 * len(leaves) + 120,
                      margin=dict(l=10, r=10, t=50, b=40), plot_bgcolor="white", paper_bgcolor="white")
    return fig


def run(signals: pd.DataFrame, built: dict, catalogue: pd.DataFrame, indicators: pd.DataFrame, mode: str,
        cfg: dict, cut: float, exclude_families: list[str] = ()) -> tuple[dict, pd.Series]:
    """Assess every organisation in ``signals`` (app signal rows) for one mode."""
    corr = built["maps"][B.MODES[mode]["map"]]
    groups = B.story_groups(corr, cut)
    names = indicators.set_index("id")["name"].to_dict()
    cat = catalogue.set_index("id")["cluster"].str[2:].to_dict()
    cluster_of = {i: cat.get(c, "") for i, c in indicators.set_index("id")["catalogue_id"].items()}
    state_col = "local_state" if mode == "change" else "national_state"
    out = {}
    s = signals[~signals["status"].isin(["missing", "closed", "context"])]
    s = s[~s["family"].isin(exclude_families)]
    for org, g in s.groupby("org"):
        g = g.drop_duplicates("indicator_id")
        st = g.set_index("indicator_id")[state_col]
        sig = st[B.is_signal(st, mode, cfg["level_states"])].index.tolist()
        avail = st[st.ne("unassessed")].index.tolist()
        out[org] = B.assess(sig, avail, corr, groups, names, cluster_of, draws=cfg.get("null_draws", 1000))
        out[org]["available"] = avail
        out[org]["signal_ids"] = sig
    return out, groups
