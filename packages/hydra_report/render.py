"""Render a ReportDataset to one self-contained HTML file."""

from collections import defaultdict
from pathlib import Path

import plotly.graph_objects as go
from jinja2 import Environment, FileSystemLoader, select_autoescape
from plotly.offline import get_plotlyjs
from plotly.subplots import make_subplots

from hydra_report.data import WATERFALL_STEPS, ReportDataset

TEMPLATES = Path(__file__).parent / "templates"
PALETTE = {
    "ink": "#1d2433",
    "muted": "#6b7385",
    "grid": "#e6e8ee",
    "accent": "#2f6fdb",
    "accent2": "#e0803a",
    "good": "#2e9d6b",
    "bad": "#cf4b4b",
    "band": "rgba(47,111,219,0.12)",
}
SERIES = ["#2f6fdb", "#e0803a", "#2e9d6b", "#8a5cd1", "#cf4b4b", "#3aa7b8"]


def _layout(fig: go.Figure, *, height: int = 360, **kwargs) -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 56, "r": 24, "t": 36, "b": 48},
        paper_bgcolor="white",
        plot_bgcolor="white",
        font={"family": "Inter, -apple-system, Segoe UI, sans-serif", "color": PALETTE["ink"]},
        legend={"orientation": "h", "y": -0.2},
        **kwargs,
    )
    fig.update_xaxes(gridcolor=PALETTE["grid"], zeroline=False)
    fig.update_yaxes(gridcolor=PALETTE["grid"], zeroline=False)
    return fig


def _html(fig: go.Figure) -> str:
    return fig.to_html(full_html=False, include_plotlyjs=False, config={"displaylogo": False})


def discrepancy_chart(dataset: ReportDataset) -> str | None:
    rows = dataset.discrepancies[:15]
    if not rows:
        return None
    labels = [
        f"{(row.event_title or row.kind)[:38]} · {row.kind.replace('neg_risk_', '')}"
        for row in rows
    ]
    fig = go.Figure()
    fig.add_bar(
        y=labels,
        x=[row.gross_edge * 100 for row in rows],
        orientation="h",
        name="Gross edge (¢ per basket)",
        marker_color=PALETTE["grid"],
        marker_line_color=PALETTE["muted"],
        marker_line_width=1,
    )
    fig.add_bar(
        y=labels,
        x=[row.net_edge * 100 for row in rows],
        orientation="h",
        name="Net of taker fees",
        marker_color=[PALETTE["good"] if row.executable else PALETTE["bad"] for row in rows],
    )
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title="cents per $1 basket")
    return _html(_layout(fig, height=max(320, 30 * len(rows) + 120), barmode="overlay"))


def basket_chart(dataset: ReportDataset) -> str | None:
    by_event = defaultdict(list)
    for quote in dataset.basket_quotes:
        if quote.sum_yes_ask is not None:
            by_event[(quote.event_id, quote.event_title)].append(quote)
    if not by_event:
        return None
    ranked = sorted(by_event.items(), key=lambda item: min(q.sum_yes_ask for q in item[1]))[:6]
    fig = go.Figure()
    for index, ((_, title), quotes) in enumerate(ranked):
        fig.add_scatter(
            x=[q.observed_at for q in quotes],
            y=[q.sum_yes_ask for q in quotes],
            mode="lines+markers" if len(quotes) < 3 else "lines",
            name=title[:40],
            line={"color": SERIES[index % len(SERIES)], "width": 2},
        )
    fig.add_hline(
        y=1.0,
        line_dash="dot",
        line_color=PALETTE["muted"],
        annotation_text="payout = 1.00",
        annotation_position="bottom right",
    )
    fig.update_yaxes(title="Σ best YES ask")
    return _html(_layout(fig, height=380))


def replay_chart(replay) -> str | None:
    points = [point for point in replay.series if point.mid is not None]
    if not points:
        return None
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28], vertical_spacing=0.06
    )
    times = [point.t for point in points]
    fig.add_scatter(
        x=times,
        y=[p.best_ask for p in points],
        line={"width": 0},
        showlegend=False,
        hoverinfo="skip",
        row=1,
        col=1,
    )
    fig.add_scatter(
        x=times,
        y=[p.best_bid for p in points],
        fill="tonexty",
        fillcolor=PALETTE["band"],
        line={"width": 0},
        name="bid–ask",
        row=1,
        col=1,
    )
    fig.add_scatter(
        x=times,
        y=[p.mid for p in points],
        name="mid",
        line={"color": PALETTE["accent"], "width": 2},
        row=1,
        col=1,
    )
    fig.add_scatter(
        x=times,
        y=[(p.spread or 0) * 100 for p in points],
        name="spread (¢)",
        line={"color": PALETTE["accent2"], "width": 1.5},
        row=2,
        col=1,
    )
    markers = [(replay.decision_time, "paper decision", PALETTE["ink"])]
    if replay.source_time is not None:
        markers.append((replay.source_time, "source event", PALETTE["bad"]))
    for when, label, color in markers:
        fig.add_vline(x=when.timestamp() * 1000, line_dash="dash", line_color=color)
        fig.add_annotation(
            x=when,
            y=1,
            yref="paper",
            text=label,
            showarrow=False,
            font={"color": color, "size": 11},
            yanchor="bottom",
        )
    fig.update_yaxes(title="price", row=1, col=1)
    fig.update_yaxes(title="¢", row=2, col=1)
    return _html(_layout(fig, height=380))


def latency_chart(dataset: ReportDataset) -> str | None:
    if not dataset.latency:
        return None
    by_strategy = defaultdict(list)
    for row in dataset.latency:
        by_strategy[row.strategy].append(row)
    fig = make_subplots(rows=1, cols=2, subplot_titles=("Net PnL (USDC)", "Fill rate"))
    for index, (strategy, rows) in enumerate(sorted(by_strategy.items())):
        rows = sorted(rows, key=lambda row: row.latency_seconds)
        labels = [row.latency_bucket for row in rows]
        color = SERIES[index % len(SERIES)]
        fig.add_scatter(
            x=labels,
            y=[row.net_pnl for row in rows],
            name=strategy,
            mode="lines+markers",
            line={"color": color},
            row=1,
            col=1,
        )
        fig.add_scatter(
            x=labels,
            y=[(row.filled + row.partial) / row.intents for row in rows],
            name=strategy,
            mode="lines+markers",
            line={"color": color, "dash": "dot"},
            showlegend=False,
            row=1,
            col=2,
        )
    fig.update_xaxes(title="latency between decision and fill")
    fig.update_yaxes(tickformat=".0%", row=1, col=2, range=[0, 1.05])
    return _html(_layout(fig, height=360))


def waterfall_chart(dataset: ReportDataset) -> str | None:
    totals = dataset.waterfall
    if not totals or all(abs(value) < 1e-12 for value in totals.values()):
        return None
    labels, values, measures = [], [], []
    for key, label, sign in WATERFALL_STEPS:
        labels.append(label)
        values.append(sign * totals.get(key, 0.0))
        measures.append("relative")
    labels.append("Net PnL")
    values.append(totals.get("net_pnl", 0.0))
    measures.append("total")
    fig = go.Figure(
        go.Waterfall(
            x=labels,
            y=values,
            measure=measures,
            increasing={"marker": {"color": PALETTE["good"]}},
            decreasing={"marker": {"color": PALETTE["bad"]}},
            totals={"marker": {"color": PALETTE["accent"]}},
            connector={"line": {"color": PALETTE["grid"]}},
            text=[f"{value:+.2f}" for value in values],
            textposition="outside",
        )
    )
    fig.update_yaxes(title="USDC (paper)")
    return _html(_layout(fig, height=380, showlegend=False))


def render_report(dataset: ReportDataset, out: Path, *, plotlyjs: str = "inline") -> Path:
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
    template = env.get_template("report.html.j2")
    replays = [(replay, replay_chart(replay)) for replay in dataset.replays]
    html = template.render(
        dataset=dataset,
        plotly_inline=get_plotlyjs() if plotlyjs == "inline" else None,
        charts={
            "discrepancies": discrepancy_chart(dataset),
            "baskets": basket_chart(dataset),
            "latency": latency_chart(dataset),
            "waterfall": waterfall_chart(dataset),
        },
        replays=[(replay, chart) for replay, chart in replays if chart],
        palette=PALETTE,
    )
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
