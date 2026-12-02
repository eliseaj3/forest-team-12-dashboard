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


# ---------------------------------------------------------------------------
# Issue #25: the customer-state filter on screen 1.

ALL_STATES = "All states"
STATE_FILTER = "Customer state"

# Independent road for the list: for each state, count its delivered orders
# with a scalar subquery on orders (the production list groups after a join).
INDEPENDENT_ELIGIBLE_STATES = """
    SELECT s.state
    FROM (SELECT DISTINCT state FROM customers) AS s
    WHERE (
        SELECT COUNT(*) FROM orders AS o
        WHERE o.status = 'delivered' AND o.delivered_at IS NOT NULL
          AND o.customer_id IN (SELECT customer_id FROM customers WHERE state = s.state)
    ) >= 300
"""

# Independent road for a state's figures: the state's customers come from a
# subquery instead of a join.
INDEPENDENT_STATE_COUNTS = """
    SELECT
        SUM(CASE WHEN delivered_at::date - estimated_delivery_date > 0
                 THEN 1 ELSE 0 END) AS late_orders,
        COUNT(*) AS delivered_orders
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND customer_id IN (SELECT customer_id FROM customers WHERE state = :state)
"""
INDEPENDENT_STATE_DELAYS = """
    SELECT delivered_at::date - estimated_delivery_date AS days_late
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND delivered_at::date - estimated_delivery_date > 0
      AND customer_id IN (SELECT customer_id FROM customers WHERE state = :state)
"""


def _state_filter(app):
    boxes = [box for box in app.sidebar.selectbox if box.label == STATE_FILTER]
    assert len(boxes) == 1, f"The sidebar must have one {STATE_FILTER!r} filter"
    return boxes[0]


def test_ac13_state_list_reconciles(app, engine):
    """The filter offers exactly the states that have 300+ delivered orders."""
    from dashboard.metrics import eligible_states

    with engine.connect() as connection:
        codes = set(connection.execute(text(INDEPENDENT_ELIGIBLE_STATES)).scalars())
    listed = eligible_states(engine)
    assert set(listed["state"]) == codes
    assert _state_filter(app).options == [ALL_STATES] + list(listed["state_name"])


def test_ac13_state_list_shows(app):
    """Camila sees All states first, then 21 full state names, A to Z."""
    options = _state_filter(app).options
    assert options[0] == ALL_STATES
    names = options[1:]
    assert len(names) == 21
    assert names == sorted(names)
    assert "São Paulo" in names and "SP" not in names
    assert _state_filter(app).value == ALL_STATES


def test_ac13_screen1_reconciles(app, engine):
    """With São Paulo chosen, screen 1 agrees with independent SQL for SP."""
    with engine.connect() as connection:
        late, delivered = connection.execute(
            text(INDEPENDENT_STATE_COUNTS), {"state": "SP"}
        ).one()
        delays = list(
            connection.execute(text(INDEPENDENT_STATE_DELAYS), {"state": "SP"}).scalars()
        )
    _state_filter(app).set_value("São Paulo").run()
    assert not app.exception
    assert _metric(app, "Late share") == f"{100 * late / delivered:.2f}%"
    assert f"{late:,} of {delivered:,}" in _main_text(app)
    assert _metric(app, "Median days late") == f"{median(delays):g} days"
    p90 = quantiles(delays, n=10, method="inclusive")[8]
    assert _metric(app, "90th-percentile days late") == f"{p90:g} days"


def test_ac13_screen1_shows(app):
    """São Paulo shows 4.49% late (1,820 of 40,494), median 5 and 90th percentile 17."""
    _state_filter(app).set_value("São Paulo").run()
    assert not app.exception
    assert _metric(app, "Late share") == "4.49%"
    assert "1,820 of 40,494" in _main_text(app)
    assert _metric(app, "Median days late") == "5 days"
    assert _metric(app, "90th-percentile days late") == "17 days"
    _state_filter(app).set_value(ALL_STATES).run()
    assert _metric(app, "Late share") == "6.77%"
