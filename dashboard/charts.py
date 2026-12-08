"""Every headline, number tile, and chart on the dashboard, in one house style.

design.md states the style rules in words; this module is where they live in
code. Views call these helpers instead of drawing charts directly, so a view
built by any teammate, in any session, looks like the rest of the dashboard.
To change the look, change the rule in design.md and the matching line here
(and the theme in .streamlit/config.toml), never one view at a time.
In Make it yours the look is the team's to change: change it here and in
design.md in the same commit.

Number kinds: "money" ($1,234, or $5.65 under $10), "count" (1,234),
"percent" (12.3%, from a fraction such as 0.123), "change" (+71% or −1%,
from a fraction, signed), "score" (4.30),
and "days" (7 days).
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# The accent marks what the headline is about; everything else is neutral.
# Red is kept for a loss or a miss. The accent matches primaryColor in
# .streamlit/config.toml.
ACCENT = "#C2510C"
NEUTRAL = "#767676"
NEGATIVE = "#B23B3B"
TEXT = "#111111"
BACKGROUND = "#F7F5F0"

# d3 formats for chart labels, Python formats for headline numbers. Money
# under $10 keeps its cents: a $5.65 average order must not read as $6.
_D3 = {"money": "$,.0f", "count": ",.0f", "percent": ".1%", "percent_precise": ".2%", "percent_whole": ".0%", "change": "+.0%", "cents": "$,.2f", "score": ".2f", "days": ",.1f"}
_PY = {"money": "${:,.0f}", "count": "{:,.0f}", "percent": "{:.1%}", "percent_precise": "{:.2%}", "percent_whole": "{:.0%}", "change": "{:+.0%}", "cents": "${:,.2f}", "score": "{:.2f}", "days": "{:,.0f} days"}
# Axis ticks drop trailing zeros (10%, not 10.0%); values on marks keep theirs.
_AXIS = {**_D3, "percent": "~%", "percent_precise": "~%", "score": "~g", "days": "~g"}


def _kind(kind: str, largest: float) -> str:
    return "cents" if kind == "money" and abs(largest) < 10 else kind


def fmt(value, kind: str) -> str:
    """One number written the house way, for headlines and captions."""
    if kind == "days" and not float(value).is_integer():
        return f"{float(value):,.1f} days"
    text = _PY[_kind(kind, float(value))].format(float(value))
    return text.replace("-", "−") if kind == "change" else text


def headline(takeaway: str, note: str = "") -> None:
    """A section's headline: the takeaway as a sentence, then what it measures.

    takeaway: the answer, with its number ("The South earns 35% of sales").
    note: the metric, its period, and its filters, from the spec.
    """
    st.subheader(takeaway)
    if note:
        st.caption(note)


def kpi_row(tiles: list[dict]) -> None:
    """A row of headline numbers, each against a comparison.

    Each tile is {"label", "value", "kind"} plus, optionally, "delta" (the
    change against the comparison, same kind, written to the same precision
    as the value) and "versus" (what it is compared with, such as "vs last
    year"). Optional "comparison" supplies a plain caption without implying
    that a descriptive reference is a target or a change over time.
    """
    for index, (column, tile) in enumerate(zip(st.columns(len(tiles)), tiles)):
        delta = None
        if tile.get("delta") is not None:
            sign = "+" if float(tile["delta"]) >= 0 else "-"
            precision = _kind(tile["kind"], float(tile["value"]))
            delta = sign + _PY[precision].format(abs(float(tile["delta"])))
            if tile.get("versus"):
                delta += f" {tile['versus']}"
        with column.container(border=True, key=f"kpi-{index}"):
            st.metric(
                tile["label"], fmt(tile["value"], tile["kind"]), delta,
                help=tile.get("help"),
            )
            if tile.get("comparison"):
                st.caption(tile["comparison"])


def ranked_bar(
    df: pd.DataFrame,
    label: str,
    value: str,
    kind: str = "money",
    highlight: str | None = None,
    top: int = 10,
) -> go.Figure:
    """Items ranked by size: horizontal bars, largest at the top.

    The highlighted item (the largest, unless named) gets the accent color;
    the rest stay neutral. Each bar carries its value, so the chart needs no
    axis numbers or gridlines.
    """
    data = df.nlargest(top, value)
    focus = highlight if highlight is not None else data.iloc[0][label]
    colors = [ACCENT if item == focus else NEUTRAL for item in data[label]]
    d3 = _D3[_kind(kind, data[value].abs().max())]
    fig = px.bar(data, x=value, y=label, orientation="h")
    fig.update_traces(
        marker_color=colors,
        texttemplate=f"%{{x:{d3}}}",
        textposition="outside",
        cliponaxis=False,
        hovertemplate=f"%{{y}}: %{{x:{d3}}}<extra></extra>",
    )
    fig.update_yaxes(categoryorder="total ascending", title=None)
    fig.update_xaxes(visible=False, rangemode="tozero")
    return _house(fig, height=max(240, 34 * len(data) + 60))


def trend_line(df: pd.DataFrame, date: str, value: str, kind: str = "money") -> go.Figure:
    """Change over time: one line in the accent color, the latest value labeled."""
    data = df.sort_values(date)
    d3 = _D3[_kind(kind, data[value].abs().max())]
    fig = px.line(data, x=date, y=value)
    fig.update_traces(
        line={"color": ACCENT, "width": 3},
        hovertemplate=f"%{{x}}: %{{y:{d3}}}<extra></extra>",
    )
    last = data.iloc[-1]
    fig.add_annotation(
        x=last[date], y=last[value], text=fmt(last[value], kind),
        showarrow=False, xanchor="left", xshift=8, font={"color": TEXT, "size": 14},
    )
    fig.update_xaxes(title=None, showgrid=False)
    fig.update_yaxes(title=None, tickformat=d3, gridcolor="#ECEEF1")
    return _house(fig, height=320)


def show(fig: go.Figure) -> None:
    """Put a chart on the page, full width, without the toolbar."""
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})


def ordered_bar(
    df: pd.DataFrame,
    label: str,
    value: str,
    kind: str = "count",
    *,
    colors: dict | None = None,
    maximum: float | None = None,
    height: int = 280,
    reference: tuple[float, str] | None = None,
) -> go.Figure:
    """Comparison bars in the supplied meaningful order, with direct labels.

    Callers also use this for already-ranked state lists, whose labels include
    denominators and overlap text. A named reference is a comparison, not a target.
    """
    data = df.reset_index(drop=True)
    palette = colors or {}
    labels = data[label].tolist()
    fig = go.Figure(go.Bar(
        x=data[value].tolist(), y=labels, orientation="h",
        marker_color=[palette.get(item, NEUTRAL) for item in labels],
        text=[fmt(item, kind) for item in data[value]],
        textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{text}<extra></extra>",
    ))
    fig.update_yaxes(
        categoryorder="array", categoryarray=labels, autorange="reversed",
        title=None, automargin=True,
    )
    upper = maximum if maximum is not None else max(float(data[value].max()) * 1.3, 1)
    fig.update_xaxes(range=[0, upper], title=None, showgrid=False,
                     tickformat=_AXIS[kind], zeroline=False)
    if reference is not None:
        position, caption = reference
        fig.add_vline(x=position, line_color=TEXT, line_dash="dot", line_width=1)
        fig.add_annotation(x=position, y=1.08, yref="paper", text=caption,
                           showarrow=False, xanchor="left", font={"size": 11})
    _house(fig, height=height)
    fig.update_layout(margin={"l": 0, "r": 65, "t": 42 if reference else 12, "b": 35})
    return fig


def monthly_lines(
    df: pd.DataFrame,
    series: list[dict],
    kind: str,
    *,
    reference: tuple[float, str] | None = None,
    focus_months: list[str] | None = None,
    height: int = 330,
    insufficient_history: bool = False,
    too_few_orders: list | None = None,
) -> go.Figure:
    """Historical monthly lines on one fixed timeline, with launch/focus labels.

    Each series provides a column, label, color, and optional dash. Missing
    values remain gaps: Q9's comparison intentionally starts in April 2024.
    too_few_orders: months with no value because they hold too few orders
    (spec AC-14); each is marked in grey on the baseline, labelled as such.
    """
    data = df.sort_values("month")
    fig = go.Figure()
    # design.md: Q9 growth shows whole percentages on screen, one decimal on hover.
    hover_format = "+.1%" if kind == "change" else _D3[kind]
    for item in series:
        fig.add_trace(go.Scatter(
            x=data["month"].tolist(), y=data[item["column"]].tolist(),
            name=item["label"], mode="lines+markers", connectgaps=False,
            line={"color": item["color"], "width": 2.5,
                  "dash": item.get("dash", "solid")},
            marker={"size": 4},
            hovertemplate=(f"%{{x|%b %Y}} · {item['label']}: "
                           f"%{{y:{hover_format}}}<extra></extra>"),
        ))
    fig.add_vrect(
        x0="2024-01-01", x1="2024-06-01", fillcolor=NEUTRAL,
        opacity=0.13, layer="below", line_width=0,
    )
    fig.add_annotation(
        x="2024-03-15", y=1.16, yref="paper", showarrow=False,
        text="Launch ramp-up · Jan–May 2024", font={"size": 11, "color": TEXT},
    )
    for index, month in enumerate(sorted(focus_months or [])):
        caption = pd.Timestamp(month).strftime("%b %Y")
        fig.add_vline(x=month, line_color=TEXT, line_dash="dot", line_width=1)
        fig.add_annotation(x=month, y=1.04 + .10 * (index % 2), yref="paper", text=caption,
                           showarrow=False, font={"size": 11, "color": TEXT})
    if insufficient_history:
        fig.add_annotation(
            x="2024-02-01", y=.5, yref="paper", showarrow=False,
            text="Jan–Mar 2024:<br>not enough history", font={"size": 11, "color": TEXT},
            bgcolor=BACKGROUND,
        )
    # A thin month has no value, so it is a grey band over its calendar month,
    # not a point on the axis (a dot at 0 would read as "0% late").
    for month in too_few_orders or []:
        start = pd.Timestamp(month)
        fig.add_vrect(
            x0=start, x1=start + pd.offsets.MonthBegin(1),
            fillcolor=NEUTRAL, opacity=0.45, layer="below", line_width=0,
        )
    if too_few_orders:
        # One label, along the bottom edge, so it never covers the line.
        fig.add_annotation(
            x=pd.Timestamp(min(too_few_orders)), y=.02, yref="paper",
            xanchor="left", yanchor="bottom", showarrow=False, text="Too few orders",
            font={"size": 11, "color": TEXT},
        )
    if reference is not None:
        position, caption = reference
        fig.add_trace(go.Scatter(
            x=data["month"].tolist(), y=[position] * len(data), name=caption,
            mode="lines", line={"color": NEUTRAL, "dash": "dash", "width": 2},
            hovertemplate=f"{caption}: %{{y:.2%}}<extra></extra>",
        ))
    fig.update_xaxes(
        range=["2023-12-20", "2025-08-15"], type="date", dtick="M2",
        tick0="2024-01-01", tickformat="%b\n%Y", title=None, showgrid=False,
        fixedrange=True,
    )
    fig.update_yaxes(
        tickformat=_AXIS[kind], rangemode="tozero", gridcolor="#ECEEF1",
        title=None, fixedrange=True,
    )
    _house(fig, height=height)
    fig.update_layout(
        margin={"l": 70, "r": 45, "t": 65, "b": 65},
        showlegend=True, legend={"orientation": "h", "y": -0.25, "x": 0},
        hovermode="x unified",
    )
    return fig


def nothing_to_show(what: str = "these filters") -> None:
    """The note shown when a filter leaves no rows."""
    st.info(f"No data for {what}. Try a different selection to see results.")


def _house(fig: go.Figure, height: int) -> go.Figure:
    fig.update_xaxes(tickfont={"color": TEXT})
    fig.update_yaxes(tickfont={"color": TEXT})
    fig.update_layout(
        height=height,
        margin={"l": 0, "r": 60, "t": 10, "b": 0},
        plot_bgcolor=BACKGROUND,
        paper_bgcolor=BACKGROUND,
        font={"color": TEXT, "size": 14, "family": "Arial, sans-serif"},
        showlegend=False,
    )
    return fig
