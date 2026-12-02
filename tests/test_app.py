"""Issues #20 and #21: the live dashboard's figures, four screens, and takeaways."""

import json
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


# Issue #21: Screen 2, Customer Impact (AC-4, AC-5, AC-6, AC-12).

SCREEN2 = "Customer Impact"
SCREEN2_TAKEAWAY = "Late orders average 2.27 stars versus 4.29 on time."
BANDS = ["On time", "1–3 days late", "4–7 days late", "8+ days late"]

# Independent road for reviews: rank each order's reviews with ROW_NUMBER
# (not DISTINCT ON or NOT EXISTS) and return one row per reviewed delivered
# order; Python then groups and averages. Same-day delivery is on time.
INDEPENDENT_REVIEWS = """
    WITH ranked AS (
        SELECT order_id, score,
               ROW_NUMBER() OVER (PARTITION BY order_id
                                  ORDER BY created_on DESC, review_id DESC) AS rn
        FROM reviews
    )
    SELECT o.delivered_at::date - o.estimated_delivery_date AS days_late, ranked.score
    FROM orders AS o
    JOIN ranked ON ranked.order_id = o.order_id AND ranked.rn = 1
    WHERE o.status = 'delivered' AND o.delivered_at IS NOT NULL
"""


@pytest.fixture
def screen2(app):
    """The dashboard opened on Screen 2."""
    app.sidebar.radio[0].set_value(SCREEN2).run()
    assert not app.exception, "Screen 2 must open without an exception"
    return app


@pytest.fixture(scope="module")
def reviews(engine):
    """(days late, score) for every reviewed delivered order, by the independent road."""
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(text(INDEPENDENT_REVIEWS))]


def _average(scores):
    return sum(scores) / len(scores)


def _band(days_late):
    if days_late <= 0:
        return "On time"
    if days_late <= 3:
        return "1–3 days late"
    if days_late <= 7:
        return "4–7 days late"
    return "8+ days late"


def _bar_charts(app):
    """Each bar chart on the main screen, in screen order, as [(label, shown value)]."""
    charts = []
    for chart in app.main.get("plotly_chart"):
        for trace in json.loads(chart.proto.spec)["data"]:
            if trace.get("type") == "bar":
                charts.append(list(zip(trace["y"], trace["text"])))
    return charts


def _on_time_vs_late(app):
    """Screen 2's two On time / Late charts: Q3 (scores) first, then Q4 (1-star shares)."""
    pairs = [c for c in _bar_charts(app) if [label for label, _ in c] == ["On time", "Late"]]
    assert len(pairs) == 2, "Screen 2 must show the Q3 and Q4 on time vs late charts"
    return pairs


def _q5(app):
    bands = [c for c in _bar_charts(app) if [label for label, _ in c] == BANDS]
    assert len(bands) == 1, "Screen 2 must show the Q5 lateness-band chart once"
    return bands[0]


def test_ac4_screen2_reconciles(screen2, reviews):
    """The review scores on screen 2 agree with an independent count of latest reviews."""
    on_time = [score for days, score in reviews if days <= 0]
    late = [score for days, score in reviews if days > 0]
    q3, _ = _on_time_vs_late(screen2)
    assert q3 == [("On time", f"{_average(on_time):.2f}"), ("Late", f"{_average(late):.2f}")]
    assert _metric(screen2, "Late review score") == f"{_average(late):.2f}"
    assert f"vs {_average(on_time):.2f} on time" in _main_text(screen2)
    assert f"{len(on_time):,} on-time and {len(late):,} late reviewed orders" in _main_text(screen2)


def test_ac4_screen2_shows(screen2):
    """Camila sees late orders average 2.27 stars against 4.29 on time."""
    q3, _ = _on_time_vs_late(screen2)
    assert q3 == [("On time", "4.29"), ("Late", "2.27")]
    assert _metric(screen2, "Late review score") == "2.27"
    assert "89,443 on-time and 6,381 late reviewed orders" in _main_text(screen2)


def test_ac5_screen2_reconciles(screen2, reviews):
    """The 1-star shares on screen 2 agree with the independent count."""
    def one_star(scores):
        return sum(1 for score in scores if score == 1) / len(scores)
    on_time = one_star([score for days, score in reviews if days <= 0])
    late = one_star([score for days, score in reviews if days > 0])
    _, q4 = _on_time_vs_late(screen2)
    assert q4 == [("On time", f"{on_time:.1%}"), ("Late", f"{late:.1%}")]
    assert _metric(screen2, "Late 1-star share") == f"{late:.1%}"
    assert f"vs {on_time:.1%} on time" in _main_text(screen2)


def test_ac5_screen2_shows(screen2):
    """Camila sees 53.8% of late orders get 1 star, against 6.6% on time."""
    _, q4 = _on_time_vs_late(screen2)
    assert q4 == [("On time", "6.6%"), ("Late", "53.8%")]
    assert _metric(screen2, "Late 1-star share") == "53.8%"


def test_ac6_screen2_reconciles(screen2, reviews):
    """Each lateness band's score agrees with the independent count, in band order."""
    expected = [
        (band, f"{_average([s for days, s in reviews if _band(days) == band]):.2f}")
        for band in BANDS
    ]
    assert _q5(screen2) == expected
    assert _metric(screen2, "8+ days score") == expected[-1][1]


def test_ac6_screen2_shows(screen2):
    """Scores fall 4.29, 3.29, 2.11, 1.70 as lateness grows, in that order."""
    assert _q5(screen2) == list(zip(BANDS, ["4.29", "3.29", "2.11", "1.70"]))
    assert _metric(screen2, "8+ days score") == "1.70"


def test_ac12_screen2_headline_shows(screen2):
    """Screen 2 opens with its single agreed takeaway before its figures."""
    headlines = [
        element
        for kind in ("title", "header", "subheader")
        for element in screen2.main.get(kind)
        if element.value == SCREEN2_TAKEAWAY
    ]
    assert len(headlines) == 1, "Screen 2 must show its takeaway headline once"
    content = [
        element
        for element in screen2.main
        if element.type in ("title", "header", "subheader", "metric", "plotly_chart")
        and getattr(element, "value", None) != SCREEN2
    ]
    assert content and content[0].value == SCREEN2_TAKEAWAY, (
        "The takeaway must precede Screen 2's figures and question headings"
    )


# ---------------------------------------------------------------------------
# Issue #26: the customer-state filter on screen 2 (AC-13).

# Independent road for a state's reviews: the same ROW_NUMBER ranking as
# INDEPENDENT_REVIEWS, with the state's customers found by subquery.
INDEPENDENT_STATE_REVIEWS = """
    WITH ranked AS (
        SELECT order_id, score,
               ROW_NUMBER() OVER (PARTITION BY order_id
                                  ORDER BY created_on DESC, review_id DESC) AS rn
        FROM reviews
    )
    SELECT o.delivered_at::date - o.estimated_delivery_date AS days_late, ranked.score
    FROM orders AS o
    JOIN ranked ON ranked.order_id = o.order_id AND ranked.rn = 1
    WHERE o.status = 'delivered' AND o.delivered_at IS NOT NULL
      AND o.customer_id IN (SELECT customer_id FROM customers WHERE state = :state)
"""


def test_ac13_screen2_reconciles(screen2, engine):
    """With São Paulo chosen, screen 2's scores agree with independent SQL for SP."""
    with engine.connect() as connection:
        sp_reviews = [
            tuple(row)
            for row in connection.execute(text(INDEPENDENT_STATE_REVIEWS), {"state": "SP"})
        ]
    on_time = [score for days, score in sp_reviews if days <= 0]
    late = [score for days, score in sp_reviews if days > 0]
    _state_filter(screen2).set_value("São Paulo").run()
    assert not screen2.exception
    q3, q4 = _on_time_vs_late(screen2)
    assert q3 == [("On time", f"{_average(on_time):.2f}"), ("Late", f"{_average(late):.2f}")]
    one_star = lambda scores: sum(1 for s in scores if s == 1) / len(scores)
    assert q4 == [("On time", f"{one_star(on_time):.1%}"), ("Late", f"{one_star(late):.1%}")]
    assert _metric(screen2, "Late review score") == f"{_average(late):.2f}"
    assert f"{len(on_time):,} on-time and {len(late):,} late reviewed orders" in _main_text(screen2)
    expected_bands = [
        (band, f"{_average([s for days, s in sp_reviews if _band(days) == band]):.2f}")
        for band in BANDS
    ]
    assert _q5(screen2) == expected_bands


def test_ac13_screen2_shows(screen2):
    """São Paulo shows 4.32 on time vs 2.55 late; All states brings back 4.29 vs 2.27."""
    _state_filter(screen2).set_value("São Paulo").run()
    assert not screen2.exception
    q3, _ = _on_time_vs_late(screen2)
    assert q3 == [("On time", "4.32"), ("Late", "2.55")]
    assert _metric(screen2, "Late review score") == "2.55"
    _state_filter(screen2).set_value(ALL_STATES).run()
    q3, _ = _on_time_vs_late(screen2)
    assert q3 == [("On time", "4.29"), ("Late", "2.27")]


def test_ac13_screen2_keeps_state_between_screens(screen2):
    """A state chosen on screen 1 is still chosen when Camila opens screen 2."""
    screen2.sidebar.radio[0].set_value(SCREENS[0]).run()
    _state_filter(screen2).set_value("São Paulo").run()
    screen2.sidebar.radio[0].set_value(SCREEN2).run()
    assert not screen2.exception
    assert _state_filter(screen2).value == "São Paulo"
    q3, _ = _on_time_vs_late(screen2)
    assert q3 == [("On time", "4.32"), ("Late", "2.55")]


def test_ac13_screen2_sidebar_scope_names_the_state(screen2):
    """The sidebar note under the filter (design.md, screen 2) follows the chosen state."""
    _state_filter(screen2).set_value("São Paulo").run()
    assert not screen2.exception
    notes = [c.value for c in screen2.sidebar.caption]
    assert any(
        n.startswith("São Paulo · Full historical period")
        and "Latest review per delivered order" in n
        for n in notes
    )
