"""Issues #20, #21 and #23: the live dashboard's figures, four screens, and takeaways."""

import json
import re
from pathlib import Path
from statistics import median, quantiles

import pandas as pd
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
        dashboard.button(key="begin-briefing").click().run()
        assert not dashboard.exception, "The cover must open the first analysis screen"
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
    assert "6,534 of 96,470 delivered orders are late." in [
        heading.value for heading in app.main.subheader
    ]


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
    assert navigation[0].options == ["Cover", *SCREENS]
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
        # Q1–Q10 remain internal references, not leadership-facing labels.
        visible_text = "\n".join([
            _main_text(app),
            *(tile.label for tile in app.metric),
            *(element.label for element in app.sidebar.radio),
            *(element.label for element in app.sidebar.selectbox),
            *(element.value for element in app.sidebar.caption),
        ])
        assert not re.search(r"\bQ(?:10|[1-9])\b", visible_text), screen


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


# ---------------------------------------------------------------------------
# Issue #23: Screen 4, Seasonal Planning, main monthly chart (AC-9, AC-12).

SCREEN4 = "Seasonal Planning"
SCREEN4_TAKEAWAY = "March 2025 peaked at 19.0% late, versus 4.44% normal."
Q8_LINE = "Monthly late share"
WINDOW = [str(m) for m in pd.period_range("2024-01", "2025-08", freq="M")]

# Independent road for monthly late share: group the orders table alone by
# EXTRACT(YEAR/MONTH) (no customer join, no date_trunc), then let Python take
# the median month and the three months furthest above it.
INDEPENDENT_MONTHLY = """
    SELECT EXTRACT(YEAR FROM ordered_at)::int AS yr,
           EXTRACT(MONTH FROM ordered_at)::int AS mo,
           COUNT(*) AS delivered,
           SUM(CASE WHEN delivered_at::date > estimated_delivery_date
                    THEN 1 ELSE 0 END) AS late
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
    GROUP BY yr, mo
"""


@pytest.fixture
def screen4(app):
    """The dashboard opened on Screen 4."""
    app.sidebar.radio[0].set_value(SCREEN4).run()
    assert not app.exception, "Screen 4 must open without an exception"
    return app


@pytest.fixture(scope="module")
def monthly(engine):
    """{'YYYY-MM': late share as a fraction} for the 20 months, by the independent road."""
    with engine.connect() as connection:
        rows = connection.execute(text(INDEPENDENT_MONTHLY)).all()
    return {f"{yr}-{mo:02d}": late / delivered for yr, mo, delivered, late in rows}


def _q8(app):
    """Screen 4's main chart: its monthly line, normal-month line and highlighted months."""
    found = []
    for chart in app.main.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        lines = {trace.get("name"): trace for trace in spec["data"]}
        if Q8_LINE in lines:
            found.append((spec, lines))
    assert len(found) == 1, "Screen 4 must show the monthly late share chart once"
    spec, lines = found[0]
    line = lines[Q8_LINE]
    normal = [t for name, t in lines.items() if name and name.startswith("Normal month")]
    assert len(normal) == 1, "The monthly chart must carry one normal-month reference line"
    highlighted = sorted(
        shape["x0"][:7] for shape in spec["layout"].get("shapes", [])
        if shape.get("type") == "line"
    )
    return {
        "months": [str(x)[:7] for x in line["x"]],
        "shares": dict(zip((str(x)[:7] for x in line["x"]), line["y"])),
        "normal": set(normal[0]["y"]),
        "highlighted": highlighted,
    }


def _worst_three(shares):
    return sorted(shares, key=lambda month: (-shares[month], month))[:3]


def _month_name(month):
    return pd.Timestamp(month).strftime("%B %Y")


def test_ac9_screen4_reconciles(screen4, monthly):
    """Each month's late share, the normal month and the three highlights agree with independent SQL."""
    q8 = _q8(screen4)
    assert q8["months"] == WINDOW
    for month in WINDOW:
        assert round(q8["shares"][month], 6) == round(monthly[month], 6), month
    normal = median(monthly.values())
    assert {round(value, 6) for value in q8["normal"]} == {round(normal, 6)}
    worst = _worst_three(monthly)
    assert q8["highlighted"] == sorted(worst)
    for month in worst:
        assert _metric(screen4, _month_name(month)) == f"{monthly[month]:.1%}"
    assert f"vs {normal:.2%} normal" in _main_text(screen4)


def test_ac9_screen4_shows(screen4):
    """Twenty months, a 4.44% normal line, and exactly March 2025, February 2025 and November 2024 highlighted."""
    q8 = _q8(screen4)
    assert q8["months"] == WINDOW
    assert {f"{value:.2%}" for value in q8["normal"]} == {"4.44%"}
    assert q8["highlighted"] == ["2024-11", "2025-02", "2025-03"]
    assert _metric(screen4, "March 2025") == "19.0%"
    assert _metric(screen4, "February 2025") == "14.1%"
    assert _metric(screen4, "November 2024") == "12.4%"
    assert "vs 4.44% normal" in _main_text(screen4)


def test_ac12_screen4_headline_shows(screen4):
    """Screen 4 opens with its single agreed takeaway before its figures."""
    headlines = [
        element
        for kind in ("title", "header", "subheader")
        for element in screen4.main.get(kind)
        if element.value == SCREEN4_TAKEAWAY
    ]
    assert len(headlines) == 1, "Screen 4 must show its takeaway headline once"
    content = [
        element
        for element in screen4.main
        if element.type in ("title", "header", "subheader", "metric", "plotly_chart")
        and getattr(element, "value", None) != SCREEN4
    ]
    assert content and content[0].value == SCREEN4_TAKEAWAY, (
        "The takeaway must precede Screen 4's figures and question headings"
    )


# ---------------------------------------------------------------------------
# Issue #23, added after Elise's review of PR #44 (approved by Joe Viscione):
# the state filter on Screen 4's main chart (AC-13 São Paulo, AC-14 thin months).

INDEPENDENT_STATE_MONTHLY = """
    SELECT EXTRACT(YEAR FROM ordered_at)::int AS yr,
           EXTRACT(MONTH FROM ordered_at)::int AS mo,
           COUNT(*) AS delivered,
           SUM(CASE WHEN delivered_at::date > estimated_delivery_date
                    THEN 1 ELSE 0 END) AS late
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
      AND customer_id IN (SELECT customer_id FROM customers WHERE state = :state)
    GROUP BY yr, mo
"""


def test_ac13_screen4_sao_paulo_reconciles(screen4, engine):
    """With São Paulo chosen, every month, the normal line and the highlights agree with independent SQL."""
    with engine.connect() as connection:
        rows = connection.execute(text(INDEPENDENT_STATE_MONTHLY), {"state": "SP"}).all()
    shares = {f"{yr}-{mo:02d}": late / delivered for yr, mo, delivered, late in rows}
    _state_filter(screen4).set_value("São Paulo").run()
    assert not screen4.exception
    q8 = _q8(screen4)
    assert q8["months"] == WINDOW
    for month in WINDOW:
        assert round(q8["shares"][month], 6) == round(shares[month], 6), month
    normal = median(shares.values())
    assert {f"{value:.2%}" for value in q8["normal"]} == {f"{normal:.2%}"} == {"3.26%"}
    assert q8["highlighted"] == sorted(_worst_three(shares))
    assert any(c.value.startswith("São Paulo · ") for c in screen4.sidebar.caption)


def test_ac14_screen4_ceara_thin_months_shows(screen4):
    """Ceará: Jan–Mar 2024 show "too few orders" with no value; normal 4.76%; highlights 50.5%, 39.3%, 26.2%."""
    _state_filter(screen4).set_value("Ceará").run()
    assert not screen4.exception
    q8 = _q8(screen4)
    assert [q8["shares"][m] for m in ("2024-01", "2024-02", "2024-03")] == [None, None, None]
    assert {f"{value:.2%}" for value in q8["normal"]} == {"4.76%"}
    assert q8["highlighted"] == ["2024-11", "2025-02", "2025-03"]
    assert _metric(screen4, "March 2025") == "50.5%"
    assert _metric(screen4, "February 2025") == "39.3%"
    assert _metric(screen4, "November 2024") == "26.2%"
    text_shown = _main_text(screen4)
    assert "Too few orders" in text_shown and "Jan 2024, Feb 2024, Mar 2024" in text_shown
    assert any("17 of 20" in c.value for c in screen4.sidebar.caption)


def test_ac14_screen4_sergipe_note_shows(screen4):
    """Sergipe (no month at 30+ delivered orders): a short note in place of the charts."""
    _state_filter(screen4).set_value("Sergipe").run()
    assert not screen4.exception
    assert screen4.main.get("plotly_chart") == [] or len(screen4.main.get("plotly_chart")) == 0
    assert len(screen4.metric) == 0
    headlines = [element.value for element in screen4.main.get("subheader")]
    assert headlines and headlines[0] == "Sergipe has too few orders for a monthly view."


# ---------------------------------------------------------------------------
# Issue #24: Screen 4, supporting charts (AC-1, AC-10, AC-11).

Q9_LINE = "Volume change vs previous 3 months"
Q10_PROMISED = "Median promised days"
Q10_ACTUAL = "Median actual days"
HIGHLIGHTS = ["2024-11", "2025-02", "2025-03"]

# Independent road for volume: count all orders per month straight from the
# orders table, then let Python average the three months before each one.
INDEPENDENT_VOLUME = """
    SELECT EXTRACT(YEAR FROM ordered_at)::int AS yr,
           EXTRACT(MONTH FROM ordered_at)::int AS mo,
           COUNT(*) AS placed
    FROM orders
    WHERE ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
    GROUP BY yr, mo
"""

# Independent road for delivery days: one row per delivered order; Python
# takes the medians (the app uses SQL percentile_cont).
INDEPENDENT_DAYS = """
    SELECT EXTRACT(YEAR FROM ordered_at)::int AS yr,
           EXTRACT(MONTH FROM ordered_at)::int AS mo,
           estimated_delivery_date - ordered_at::date AS promised,
           delivered_at::date - ordered_at::date AS actual
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
"""


@pytest.fixture(scope="module")
def volume_change_by_month(engine):
    """{'YYYY-MM': % change vs the previous 3 months, or None} by the independent road."""
    with engine.connect() as connection:
        rows = connection.execute(text(INDEPENDENT_VOLUME)).all()
    placed = {f"{yr}-{mo:02d}": n for yr, mo, n in rows}
    result = {}
    for index, month in enumerate(WINDOW):
        if index < 3:
            result[month] = None
        else:
            prior = [placed.get(WINDOW[index - back], 0) for back in (1, 2, 3)]
            result[month] = (placed.get(month, 0) / (sum(prior) / 3) - 1) * 100
    return result


@pytest.fixture(scope="module")
def days_by_month(engine):
    """{'YYYY-MM': (median promised, median actual)} by the independent road."""
    with engine.connect() as connection:
        rows = connection.execute(text(INDEPENDENT_DAYS)).all()
    grouped = {}
    for yr, mo, promised, actual in rows:
        grouped.setdefault(f"{yr}-{mo:02d}", ([], []))
        grouped[f"{yr}-{mo:02d}"][0].append(promised)
        grouped[f"{yr}-{mo:02d}"][1].append(actual)
    return {m: (median(p), median(a)) for m, (p, a) in grouped.items()}


def _chart_with(app, line_name):
    """The one chart on screen that draws `line_name`: its lines by name and its layout."""
    found = []
    for chart in app.main.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        lines = {trace.get("name"): trace for trace in spec["data"]}
        if line_name in lines:
            found.append((spec, lines))
    assert len(found) == 1, f"Screen 4 must show exactly one chart with {line_name!r}"
    return found[0]


def _points(trace, scale=1):
    """{month: value} from a chart line; scale=100 turns the chart's fractions into %."""
    return {str(x)[:7]: None if y is None else y * scale for x, y in zip(trace["x"], trace["y"])}


def _labels(spec):
    return " | ".join(a.get("text", "") for a in spec["layout"].get("annotations", []))


def _focus(spec):
    return sorted(
        s["x0"][:7] for s in spec["layout"].get("shapes", []) if s.get("type") == "line"
    )


def test_ac1_screen4_reconciles(screen4, volume_change_by_month):
    """Every month's volume change on the chart equals the independent SQL answer."""
    spec, lines = _chart_with(screen4, Q9_LINE)
    shown = _points(lines[Q9_LINE], 100)
    assert sorted(shown) == WINDOW, "The volume chart must cover Jan 2024 to Aug 2025"
    for month, expected in volume_change_by_month.items():
        if expected is None:
            assert shown[month] is None, f"{month} must have no value"
        else:
            assert shown[month] == pytest.approx(expected, abs=0.01), month


def test_ac1_screen4_shows(screen4):
    """January to March carry no value and a 'not enough history' note; April +37%, November +71%."""
    spec, lines = _chart_with(screen4, Q9_LINE)
    shown = _points(lines[Q9_LINE], 100)
    for month in ("2024-01", "2024-02", "2024-03"):
        assert shown[month] is None
    assert "not enough history" in _labels(spec)
    assert round(shown["2024-04"]) == 37
    assert round(shown["2024-11"]) == 71


def test_ac10_screen4_reconciles(screen4, volume_change_by_month):
    """The three highlighted months and their figures on screen match independent SQL."""
    spec, lines = _chart_with(screen4, Q9_LINE)
    assert _focus(spec) == HIGHLIGHTS
    text_on_screen = _main_text(screen4)
    for month in HIGHLIGHTS:
        expected = volume_change_by_month[month]
        sign = "+" if round(expected) > 0 else "\u2212" if round(expected) < 0 else ""
        assert f"{_month_name(month)} ({sign}{abs(round(expected))}%)" in text_on_screen, month


def test_ac10_screen4_shows(screen4):
    """November 2024 +71%, February 2025 -1%, March 2025 +10%; January-May labelled launch ramp-up."""
    spec, lines = _chart_with(screen4, Q9_LINE)
    text_on_screen = _main_text(screen4)
    assert "November 2024 (+71%)" in text_on_screen
    assert "February 2025 (\u22121%)" in text_on_screen
    assert "March 2025 (+10%)" in text_on_screen
    assert "launch ramp-up" in _labels(spec).lower()
    assert "launch ramp-up" in text_on_screen.lower()


def test_ac11_screen4_reconciles(screen4, days_by_month):
    """Each month's median promised and actual days equal the independent SQL answer."""
    spec, lines = _chart_with(screen4, Q10_PROMISED)
    promised = _points(lines[Q10_PROMISED])
    actual = _points(lines[Q10_ACTUAL])
    assert sorted(promised) == WINDOW and sorted(actual) == WINDOW
    for month in WINDOW:
        assert promised[month] == pytest.approx(days_by_month[month][0]), month
        assert actual[month] == pytest.approx(days_by_month[month][1]), month
    assert _focus(spec) == HIGHLIGHTS


def test_ac11_screen4_shows(screen4):
    """Nov 2024 23 vs 13, Feb 2025 25 vs 14, Mar 2025 22 vs 13, and October 2024 23 vs 10."""
    spec, lines = _chart_with(screen4, Q10_PROMISED)
    promised = _points(lines[Q10_PROMISED])
    actual = _points(lines[Q10_ACTUAL])
    expected = {"2024-11": (23, 13), "2025-02": (25, 14), "2025-03": (22, 13), "2024-10": (23, 10)}
    for month, (p, a) in expected.items():
        assert (round(promised[month]), round(actual[month])) == (p, a), month
    text_on_screen = _main_text(screen4)
    assert "October 2024: 23 promised / 10 actual" in text_on_screen


# ---------------------------------------------------------------------------
# Issue #27: the state filter on all of Screen 4, kept between screens, and
# customer state as the dashboard's only filter (AC-12, AC-13).

# Independent roads for São Paulo: the same per-month counts and per-order
# days as the #24 tests, limited to customers in the state by a subquery.
INDEPENDENT_STATE_VOLUME = """
    SELECT EXTRACT(YEAR FROM ordered_at)::int AS yr,
           EXTRACT(MONTH FROM ordered_at)::int AS mo,
           COUNT(*) AS placed
    FROM orders
    WHERE ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
      AND customer_id IN (SELECT customer_id FROM customers WHERE state = :state)
    GROUP BY yr, mo
"""

INDEPENDENT_STATE_DAYS = """
    SELECT EXTRACT(YEAR FROM ordered_at)::int AS yr,
           EXTRACT(MONTH FROM ordered_at)::int AS mo,
           estimated_delivery_date - ordered_at::date AS promised,
           delivered_at::date - ordered_at::date AS actual
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
      AND customer_id IN (SELECT customer_id FROM customers WHERE state = :state)
"""

# Every kind of input a viewer could use to filter or change the figures.
INPUT_WIDGETS = (
    "selectbox", "multiselect", "slider", "select_slider", "date_input",
    "time_input", "text_input", "number_input", "text_area", "checkbox",
    "toggle", "radio", "button", "color_picker",
)


def test_ac13_screen4_reconciles(screen4, engine):
    """With São Paulo chosen, both supporting charts on screen 4 equal independent SQL for SP."""
    with engine.connect() as connection:
        placed_rows = connection.execute(text(INDEPENDENT_STATE_VOLUME), {"state": "SP"}).all()
        day_rows = connection.execute(text(INDEPENDENT_STATE_DAYS), {"state": "SP"}).all()
    placed = {f"{yr}-{mo:02d}": n for yr, mo, n in placed_rows}
    grouped = {}
    for yr, mo, promised, actual in day_rows:
        grouped.setdefault(f"{yr}-{mo:02d}", ([], []))
        grouped[f"{yr}-{mo:02d}"][0].append(promised)
        grouped[f"{yr}-{mo:02d}"][1].append(actual)
    assert min(len(p) for p, _ in grouped.values()) >= 30, "SP has no thin month"

    _state_filter(screen4).set_value("São Paulo").run()
    assert not screen4.exception

    _, lines = _chart_with(screen4, Q9_LINE)
    shown = _points(lines[Q9_LINE], 100)
    assert sorted(shown) == WINDOW
    for index, month in enumerate(WINDOW):
        if index < 3:
            assert shown[month] is None, f"{month} must have no value"
        else:
            prior = sum(placed.get(WINDOW[index - back], 0) for back in (1, 2, 3)) / 3
            expected = (placed.get(month, 0) / prior - 1) * 100
            assert shown[month] == pytest.approx(expected, abs=0.01), month

    _, lines = _chart_with(screen4, Q10_PROMISED)
    promised = _points(lines[Q10_PROMISED])
    actual = _points(lines[Q10_ACTUAL])
    for month in WINDOW:
        assert promised[month] == pytest.approx(median(grouped[month][0])), month
        assert actual[month] == pytest.approx(median(grouped[month][1])), month


def test_ac13_screen4_shows(app):
    """São Paulo chosen on screen 1 stays chosen through screen 3 (no filter) to screen 4:
    20 months, normal line 3.26%, every screen 4 chart on SP; and back on screen 1, still 4.49%."""
    _state_filter(app).set_value("São Paulo").run()
    app.sidebar.radio[0].set_value("State Priorities").run()
    app.sidebar.radio[0].set_value(SCREEN4).run()
    assert not app.exception
    assert _state_filter(app).value == "São Paulo"

    q8 = _q8(app)
    assert q8["months"] == WINDOW
    assert all(q8["shares"][month] is not None for month in WINDOW), "SP has 20 charted months"
    assert {f"{value:.2%}" for value in q8["normal"]} == {"3.26%"}
    assert any(
        c.value.startswith("São Paulo · Jan 2024–Aug 2025: 20 full order months")
        for c in app.sidebar.caption
    )
    # The supporting charts highlight São Paulo's peak months, not the all-states ones.
    for line_name in (Q9_LINE, Q10_PROMISED):
        spec, _ = _chart_with(app, line_name)
        assert _focus(spec) == q8["highlighted"], line_name
    assert q8["highlighted"] != HIGHLIGHTS
    # The three peak-month tiles show São Paulo's own months and shares
    # (added after the review of PR #49).
    tiles = {metric.label: metric.value for metric in app.main.get("metric")}
    assert tiles == {
        _month_name(month): f"{q8['shares'][month]:.1%}" for month in q8["highlighted"]
    }

    app.sidebar.radio[0].set_value(SCREENS[0]).run()
    assert not app.exception
    assert _state_filter(app).value == "São Paulo"
    assert _metric(app, "Late share") == "4.49%"


def test_ac12_only_filter_shows(app):
    """Customer state is the only filter: on screens 1, 2 and 4, starting at All states; none on screen 3."""
    for screen in SCREENS:
        app.sidebar.radio[0].set_value(screen).run()
        assert not app.exception, screen
        inputs = sorted(
            (kind, element.label) for kind in INPUT_WIDGETS for element in app.get(kind)
        )
        expected = [("radio", "Navigation")]
        if screen != "State Priorities":
            expected.append(("selectbox", STATE_FILTER))
        assert inputs == sorted(expected), screen
        if screen != "State Priorities":
            assert _state_filter(app).value == ALL_STATES, screen
            assert _state_filter(app).options[0] == ALL_STATES


# ---------------------------------------------------------------------------
# Issues #58 and #59 (final review): the Q9 and Q10 headlines state their answer
# (AC-15, AC-16).

def _subheaders(app):
    return [element.value for element in app.main.get("subheader")]


def _one_subheader(app, *phrases):
    found = [s for s in _subheaders(app) if all(p in s for p in phrases)]
    assert len(found) == 1, f"Screen 4 must show one headline with {phrases!r}: {_subheaders(app)}"
    return found[0]


def test_ac15_volume_headline_names_surge(screen4):
    """November 2024 +71% is a surge; February 2025 −1% and March 2025 +10% ran late without one."""
    assert _one_subheader(screen4, "order surge") == (
        "November 2024 (+71%) came with an order surge, while February 2025 (−1%) "
        "and March 2025 (+10%) ran late without one."
    )


def test_ac15_volume_headline_chosen_state(screen4):
    """São Paulo's highlighted months all rose by less than +25%: none was a surge."""
    _state_filter(screen4).set_value("São Paulo").run()
    assert not screen4.exception
    assert _one_subheader(screen4, "order surge") == (
        "February 2025 (−4%), March 2025 (+12%) and August 2025 (+11%) "
        "ran late without an order surge."
    )


def test_ac16_headline_says_promise_held(screen4):
    """Checkout kept promising 22–25 days while delivery slowed to 13–14 days, from 10 in October 2024."""
    assert _one_subheader(screen4, "Checkout kept promising") == (
        "Checkout kept promising 22–25 days while delivery slowed to 13–14 days "
        "in the highlighted months, from 10 days in October 2024."
    )


def test_ac16_headline_chosen_state(screen4):
    """With São Paulo chosen, the headline uses São Paulo's own months and medians."""
    _state_filter(screen4).set_value("São Paulo").run()
    assert not screen4.exception
    spec, lines = _chart_with(screen4, Q10_PROMISED)
    focus = _focus(spec)
    promised = _points(lines[Q10_PROMISED])
    actual = _points(lines[Q10_ACTUAL])

    def days(value):
        return f"{value:.0f}" if float(value).is_integer() else f"{value:.1f}"

    def span(values):
        low, high = days(min(values)), days(max(values))
        return low if low == high else f"{low}–{high}"

    reference = str(pd.Period(focus[0], freq="M") - 1)
    month = pd.Period(reference, freq="M").strftime("%B %Y")
    peak_actual = [actual[m] for m in focus]
    expected_start = (
        f"Checkout kept promising {span([promised[m] for m in focus])} days while delivery "
    )
    headline = _one_subheader(screen4, "Checkout kept promising")
    assert headline.startswith(expected_start)
    assert f"{span(peak_actual)} days in the highlighted months" in headline
    assert f"{days(actual[reference])} days in {month}" in headline


# Issue #61: the polish items from the final review (design.md rules).


def _open(app, screen):
    app.sidebar.radio[0].set_value(screen).run()
    assert not app.exception, f"{screen} must open without an exception"
    return app


def _captions(app):
    return [element.value for element in app.main.caption]


def _headings(app):
    return [element.value for element in app.main.subheader]


@pytest.mark.parametrize("screen, period, markers", [
    ("Customer Impact", "4 Sep 2023–17 Oct 2025",
     ["Average review score, 0–5 stars", "1 star.", "days past the promised date"]),
    ("Seasonal Planning", "Jan 2024–Aug 2025",
     ["the dashed line", "A surge is", "Two separate medians"]),
])
def test_polish_chart_captions_name_period_and_state(app, screen, period, markers):
    _open(app, screen)
    app.sidebar.selectbox[0].set_value("São Paulo").run()
    for marker in markers:
        (caption,) = [c for c in _captions(app) if marker in c]
        assert period in caption and "São Paulo" in caption, caption


def test_polish_on_time_comparison_has_one_decimal(app):
    assert "vs 93.2% on time" in _captions(app)


def test_polish_scope_caption_is_not_repeated(app):
    scoped = [c for c in _captions(app) if "All states" in c]
    assert len(scoped) == 3
    assert sum("Historical database results" in c for c in scoped) == 1
    assert all("4 Sep 2023–17 Oct 2025" in c for c in scoped)


def test_polish_shared_states_is_plain_text(app):
    _open(app, "State Priorities")
    assert not app.main.info
    assert any(m.value.startswith("Shared states:") for m in app.main.markdown)


def test_polish_stars_lost_headline_reconciles(app, reviews):
    """The new second headline equals the gap in an independent count."""
    on_time = round(_average([s for days, s in reviews if days <= 0]), 2)
    late = round(_average([s for days, s in reviews if days > 0]), 2)
    _open(app, "Customer Impact")
    assert (f"Being late costs {on_time - late:.2f} stars per review on average."
            in _headings(app))


def test_polish_lateness_headline_says_fall(app):
    _open(app, "Customer Impact")
    assert "Review scores fall from 4.29 to 1.70 as lateness grows." in _headings(app)


def test_polish_cover_title_has_no_link_icon(app):
    _open(app, "Cover")
    assert app.main.title[0].proto.hide_anchor


@pytest.mark.parametrize("screen", SCREENS)
def test_polish_axes_have_no_needless_decimals(app, screen):
    _open(app, screen)
    for chart in app.main.get("plotly_chart"):
        layout = json.loads(chart.proto.spec)["layout"]
        for name in ("xaxis", "yaxis"):
            tickformat = layout.get(name, {}).get("tickformat", "")
            assert tickformat not in (".1%", ".2%", ".2f", ",.1f"), (screen, name)
