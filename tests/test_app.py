"""Issue #20: the live dashboard's figures, four screens, and first takeaway."""

from pathlib import Path
from statistics import median, quantiles

import pytest
import streamlit as st
from sqlalchemy import text
from streamlit.testing.v1 import AppTest

from dashboard import db


ROOT = Path(__file__).resolve().parents[1]
SCREENS = [
    "Promise Reliability",
    "Customer Impact",
    "State Priorities",
    "Seasonal Planning",
]
TAKEAWAY = "6.77% of delivered orders missed the promised date."

# Independent road: count directly from orders, without the production
# function's customer join or delivered-order CTE. Same-day delivery is on time.
INDEPENDENT_COUNTS = """
    SELECT
        SUM(CASE WHEN delivered_at::date - estimated_delivery_date > 0
                 THEN 1 ELSE 0 END) AS late_orders,
        COUNT(*) AS delivered_orders
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
"""

# Independent road: ask SQL for individual delays, then calculate the two
# percentiles in Python instead of using the production SQL percentile_cont.
# Inclusive quantiles use the same linear interpolation convention.
INDEPENDENT_DELAYS = """
    SELECT delivered_at::date - estimated_delivery_date AS days_late
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND delivered_at::date - estimated_delivery_date > 0
"""


@pytest.fixture
def app(engine, monkeypatch):
    """Run the real app against the test database, with no cached answers."""
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    st.cache_data.clear()
    try:
        dashboard = AppTest.from_file(
            str(ROOT / "streamlit_app.py"), default_timeout=60
        ).run()
        assert not dashboard.exception, "The app must load without an exception"
        yield dashboard
    finally:
        st.cache_data.clear()


def _metric(app, label):
    matches = [tile for tile in app.metric if tile.label == label]
    assert len(matches) == 1, f"Screen 1 must show exactly one {label!r} tile"
    return matches[0].value


def _main_text(app):
    """Visible text in the main screen, excluding sidebar text and metadata."""
    return "\n".join(
        element.value
        for kind in ("title", "header", "subheader", "markdown", "caption")
        for element in app.main.get(kind)
    )


def test_ac2_screen1_reconciles(app, engine):
    """The displayed late share and both order counts agree with independent SQL."""
    with engine.connect() as connection:
        late, delivered = connection.execute(text(INDEPENDENT_COUNTS)).one()
    assert delivered > 0, "Reconciliation requires delivered orders"
    assert _metric(app, "Late share") == f"{100 * late / delivered:.2f}%"
    assert f"{late:,} of {delivered:,}" in _main_text(app)


def test_ac2_screen1_shows(app):
    """The default screen reports 6.77% and the 6,534 / 96,470 population."""
    assert _metric(app, "Late share") == "6.77%"
    assert "6,534 of 96,470" in _main_text(app)


def test_ac3_screen1_reconciles(app, engine):
    """Both delay tiles agree with percentiles calculated from individual orders."""
    with engine.connect() as connection:
        delays = list(connection.execute(text(INDEPENDENT_DELAYS)).scalars())
    assert len(delays) >= 2, "Percentile reconciliation requires late orders"
    typical = median(delays)
    p90 = quantiles(delays, n=10, method="inclusive")[8]
    assert _metric(app, "Median days late") == f"{typical:g} days"
    assert _metric(app, "90th-percentile days late") == f"{p90:g} days"


def test_ac3_screen1_shows(app):
    """Camila sees the typical 7-day delay and the 22-day long-delay threshold."""
    assert _metric(app, "Median days late") == "7 days"
    assert _metric(app, "90th-percentile days late") == "22 days"


def test_ac12_screen_order_shows(app):
    """All four analysis screens can be opened in Camila's question order."""
    navigation = app.sidebar.radio
    assert len(navigation) == 1, "The sidebar must provide four-screen navigation"
    assert navigation[0].options == SCREENS
    assert navigation[0].value == SCREENS[0]
    for screen in SCREENS:
        app.sidebar.radio[0].set_value(screen).run()
        assert not app.exception, f"{screen} must open without an exception"
        assert app.sidebar.radio[0].value == screen
        headings = [
            element.value
            for kind in ("title", "header", "subheader")
            for element in app.main.get(kind)
        ]
        assert screen in headings, f"Opening {screen} must show that screen"


def test_ac12_screen1_headline_shows(app):
    """Screen 1 opens with its single agreed takeaway before its figures."""
    headlines = [
        element
        for kind in ("title", "header", "subheader")
        for element in app.main.get(kind)
        if element.value == TAKEAWAY
    ]
    assert len(headlines) == 1, "Screen 1 must show its takeaway headline once"
    content = [
        element
        for element in app.main
        if element.type in ("title", "header", "subheader", "metric", "plotly_chart")
        and getattr(element, "value", None) != SCREENS[0]
    ]
    assert content and content[0].value == TAKEAWAY, (
        "The takeaway must precede Screen 1's figures and question headings"
    )


# Issue #22 additions. Existing Issue #20 acceptance tests remain unchanged.
STATE_TAKEAWAY = (
    "The two top-five rankings share no state: smaller states lead on late rate; "
    "larger states hold most late orders."
)
RATE_NAMES = ["Alagoas", "Maranhão", "Sergipe", "Piauí", "Ceará"]
COUNT_NAMES = [
    "São Paulo", "Rio de Janeiro", "Minas Gerais", "Bahia", "Rio Grande do Sul",
]
# Test-owned names: do not borrow the production lookup we need to verify.
RANKING_NAMES = dict(zip(
    ["AL", "MA", "SE", "PI", "CE", "SP", "RJ", "MG", "BA", "RS"],
    RATE_NAMES + COUNT_NAMES,
))

# Independent road: find the customer state with a scalar subquery rather
# than the production join; SUM(CASE) rather than FILTER counts late orders.
# No date restriction: Q6 and Q7 use the full historical delivered population.
SCREEN3_STATES_SQL = """
    SELECT state, COUNT(*) AS delivered_orders,
           SUM(CASE WHEN delivered_at::date > estimated_delivery_date
                    THEN 1 ELSE 0 END) AS late_orders
    FROM (
        SELECT (SELECT c.state FROM customers c
                WHERE c.customer_id = o.customer_id) AS state,
               o.delivered_at, o.estimated_delivery_date
        FROM orders o
        WHERE o.status = 'delivered' AND o.delivered_at IS NOT NULL
    ) per_order
    GROUP BY state
"""
SCREEN3_RATE_SQL = SCREEN3_STATES_SQL + """
    HAVING COUNT(*) >= 300
    ORDER BY 1.0 * SUM(CASE WHEN delivered_at::date > estimated_delivery_date
                           THEN 1 ELSE 0 END) / COUNT(*) DESC, state ASC
    LIMIT 5
"""
# Deliberately no HAVING: every state is eligible for the late-count ranking.
SCREEN3_COUNT_SQL = SCREEN3_STATES_SQL + """
    ORDER BY late_orders DESC, state ASC
    LIMIT 5
"""


def _screen3(app):
    app.sidebar.radio[0].set_value("State Priorities").run()
    assert not app.exception, "State Priorities must open without an exception"
    return app


def _screen3_figures(app):
    import json

    figures = [json.loads(chart.proto.spec) for chart in app.main.get("plotly_chart")]
    assert len(figures) == 2, "Screen 3 must show the two side-by-side state rankings"
    assert all(len(fig["data"]) == 1 for fig in figures)
    assert all(fig["data"][0]["orientation"] == "h" for fig in figures)
    return figures


def _screen3_names(figure):
    # Approved chart labels put the state first, then supporting figures.
    return [label.split("<br>")[0] for label in figure["data"][0]["y"]]


def _screen3_tiles(app):
    tiles = list(app.main.get("metric"))
    assert len(tiles) == 3, "Screen 3 must show its three comparison tiles"
    return tiles


def _screen3_text(app):
    # Comparison text may appear beneath a tile or inside its delta.
    return _main_text(app) + "\n" + "\n".join(
        str(tile.delta or "") for tile in app.main.get("metric")
    )


def test_ac7_screen3_reconciles(app, engine):
    """Rate bars, delivered counts, and the overall reference match independent SQL."""
    with engine.connect() as connection:
        ranked = connection.execute(text(SCREEN3_RATE_SQL)).mappings().all()
        late, delivered = connection.execute(text(INDEPENDENT_COUNTS)).one()
    assert len(ranked) == 5 and all(row["delivered_orders"] >= 300 for row in ranked)
    screen = _screen3(app)
    figure = _screen3_figures(screen)[0]
    bars = figure["data"][0]
    assert _screen3_names(figure) == [RANKING_NAMES[row["state"]] for row in ranked]
    shares = [row["late_orders"] / row["delivered_orders"] for row in ranked]
    assert list(bars["x"]) == pytest.approx(shares)
    assert list(bars["text"]) == [f"{share:.1%}" for share in shares]
    for label, row in zip(bars["y"], ranked):
        assert f"{row['delivered_orders']:,} delivered" in label
    overall = late / delivered
    assert any(
        shape.get("type") == "line"
        and shape.get("x0") == pytest.approx(overall)
        and shape.get("x1") == pytest.approx(overall)
        for shape in figure["layout"].get("shapes", [])
    ), "The rate chart must show the independently verified overall-rate line"
    assert any(
        f"{overall:.1%}" in annotation.get("text", "")
        for annotation in figure["layout"].get("annotations", [])
    )
    assert _screen3_tiles(screen)[0].value == f"{shares[0]:.1%}"
    assert f"vs {overall:.1%} overall" in _screen3_text(screen)


def test_ac7_screen3_shows(app):
    """The five eligible states show full names, ranked rates, and the sample floor."""
    screen = _screen3(app)
    figure = _screen3_figures(screen)[0]
    assert _screen3_names(figure) == RATE_NAMES
    assert list(figure["data"][0]["text"]) == [
        "21.4%", "17.4%", "15.2%", "13.9%", "13.8%",
    ]
    assert figure["layout"]["yaxis"]["autorange"] == "reversed"
    assert list(figure["layout"]["yaxis"]["categoryarray"]) == list(figure["data"][0]["y"])
    visible = _screen3_text(screen)
    assert "300" in visible and "delivered orders" in visible
    assert any(term in visible.lower() for term in ("at least", "≥", ">="))
    tiles = _screen3_tiles(screen)
    assert "Alagoas" in tiles[0].label and tiles[0].value == "21.4%"
    assert "vs 6.8% overall" in visible


def test_ac8_screen3_reconciles(app, engine):
    """Unrestricted count bars, shares of all late orders, and overlap match SQL."""
    with engine.connect() as connection:
        ranked = connection.execute(text(SCREEN3_COUNT_SQL)).mappings().all()
        rates = connection.execute(text(SCREEN3_RATE_SQL)).mappings().all()
        total_late, _ = connection.execute(text(INDEPENDENT_COUNTS)).one()
    assert len(ranked) == 5
    screen = _screen3(app)
    figures = _screen3_figures(screen)
    bars = figures[1]["data"][0]
    assert _screen3_names(figures[1]) == [RANKING_NAMES[row["state"]] for row in ranked]
    assert list(bars["x"]) == [row["late_orders"] for row in ranked]
    assert list(bars["text"]) == [f"{row['late_orders']:,}" for row in ranked]
    for label, row in zip(bars["y"], ranked):
        assert f"{row['late_orders'] / total_late:.1%} of all late" in label
    independent_overlap = len(
        {row["state"] for row in rates} & {row["state"] for row in ranked}
    )
    displayed_overlap = len(set(_screen3_names(figures[0])) & set(_screen3_names(figures[1])))
    assert displayed_overlap == independent_overlap == 0
    tiles = _screen3_tiles(screen)
    assert tiles[1].value == f"{ranked[0]['late_orders']:,}"
    assert tiles[2].value == str(independent_overlap)
    assert f"of {total_late:,}" in _screen3_text(screen)


def test_ac8_screen3_shows(app):
    """Camila sees the five largest late counts and the scale/overlap comparisons."""
    screen = _screen3(app)
    figures = _screen3_figures(screen)
    figure = figures[1]
    assert _screen3_names(figure) == COUNT_NAMES
    assert list(figure["data"][0]["text"]) == ["1,820", "1,495", "519", "396", "325"]
    assert figure["layout"]["yaxis"]["autorange"] == "reversed"
    assert list(figure["layout"]["yaxis"]["categoryarray"]) == list(figure["data"][0]["y"])
    assert not figure["layout"].get("shapes"), "The count chart has its own count scale"
    assert set(_screen3_names(figures[0])).isdisjoint(_screen3_names(figure))
    tiles = _screen3_tiles(screen)
    assert "São Paulo" in tiles[1].label and tiles[1].value == "1,820"
    assert "shared" in tiles[2].label.lower() and tiles[2].value == "0"
    visible = _screen3_text(screen)
    assert "of 6,534" in visible
    assert "5 possible" in visible
    assert "all states eligible" in visible.lower()


def test_ac12_screen3_headline_shows(app):
    """One zero-overlap takeaway precedes figures; Screen 3 offers no state filter."""
    screen = _screen3(app)
    content = [
        element for element in screen.main
        if element.type in ("title", "header", "subheader", "metric", "plotly_chart")
        and getattr(element, "value", None) != "State Priorities"
    ]
    headlines = [
        element for element in content
        if element.type in ("title", "header", "subheader")
        and element.value == STATE_TAKEAWAY
    ]
    assert len(headlines) == 1, "Screen 3 must show its zero-overlap takeaway once"
    assert content[0].value == STATE_TAKEAWAY, "The takeaway must precede the figures"
    assert len(screen.sidebar.radio) == 1
    assert screen.sidebar.radio[0].label == "Navigation"
    for kind in ("selectbox", "multiselect", "select_slider", "slider", "text_input"):
        assert not screen.get(kind), "Screen 3 must not offer a customer-state filter"
    assert not screen.main.get("radio"), "Screen 3 has navigation only, no state radio"
    assert "Mockup: made-up numbers" not in [item.value for item in screen.warning]
