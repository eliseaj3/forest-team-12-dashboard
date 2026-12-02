"""The data layer: one function for each figure the dashboard shows.

Each function takes the database engine and returns a small DataFrame. The
heavy work (joining, filtering, adding up) happens in SQL on the server, so
only the finished numbers travel to the app. Queries on the course server
stop after 30 seconds; aggregating in SQL keeps them well under that.

The screens in streamlit_app.py call these functions; the tests in tests/
call the same functions and check their answers against the database.

Add one function here for each figure your spec defines.
"""

import pandas as pd
import sqlalchemy
from sqlalchemy import text


def read_sql(engine: sqlalchemy.Engine, sql: str, params: dict | None = None) -> pd.DataFrame:
    """Run one read-only query and hand back the rows.

    Values from filters go in `params` (written `:name` in the SQL), never
    pasted into the SQL text.
    """
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def about(engine: sqlalchemy.Engine) -> pd.DataFrame:
    """What this database is, in one row. Every course database has it."""
    return read_sql(engine, "SELECT display_name, description, granularity FROM meta.about")


def late_share(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """Late share of delivered orders (Q1), for all states or one customer state.

    Delivered order: status 'delivered' with a delivery date. Late: delivered
    after the estimated delivery date (by calendar day). `state` is a customer
    state code such as 'SP'; None means all states. It is passed to the query
    as a parameter.

    Returns one row: late_orders, delivered_orders, late_share_pct (0-100).
    """
    # LEFT JOIN keeps every delivered order in the all-states figure, even one
    # whose customer row is missing. The CAST lets Postgres type a NULL state.
    sql = """
        WITH delivered AS (
            SELECT o.delivered_at::date > o.estimated_delivery_date AS is_late
            FROM orders AS o
            LEFT JOIN customers AS c ON c.customer_id = o.customer_id
            WHERE o.status = 'delivered'
              AND o.delivered_at IS NOT NULL
              AND (CAST(:state AS text) IS NULL OR c.state = CAST(:state AS text))
        )
        SELECT
            COUNT(*) FILTER (WHERE is_late) AS late_orders,
            COUNT(*) AS delivered_orders,
            100.0 * COUNT(*) FILTER (WHERE is_late) / NULLIF(COUNT(*), 0) AS late_share_pct
        FROM delivered
    """
    return read_sql(engine, sql, {"state": state})


def days_late(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """How late a late order is (Q2): median and 90th percentile of days late.

    Over delivered orders that are late (status 'delivered', a delivery date,
    delivered after the estimated delivery date by calendar day). Days late =
    delivery date minus estimated delivery date. `state` is a customer state
    code such as 'SP'; None means all states. It is passed to the query as a
    parameter.

    Returns one row: late_orders, median_days_late, p90_days_late. With no
    late orders (possible only for a small state), late_orders is 0 and both
    percentiles are empty (NaN): the screen shows a short note, not a number.
    """
    # Same delivered-order filter and state handling as late_share. The
    # percentiles use percentile_cont (linear interpolation between orders).
    sql = """
        WITH late AS (
            SELECT o.delivered_at::date - o.estimated_delivery_date AS days_late
            FROM orders AS o
            LEFT JOIN customers AS c ON c.customer_id = o.customer_id
            WHERE o.status = 'delivered'
              AND o.delivered_at IS NOT NULL
              AND o.delivered_at::date > o.estimated_delivery_date
              AND (CAST(:state AS text) IS NULL OR c.state = CAST(:state AS text))
        )
        SELECT
            COUNT(*) AS late_orders,
            percentile_cont(0.5) WITHIN GROUP (ORDER BY days_late) AS median_days_late,
            percentile_cont(0.9) WITHIN GROUP (ORDER BY days_late) AS p90_days_late
        FROM late
    """
    return read_sql(engine, sql, {"state": state})


# Delivered orders with a review, one row per order: its latest review's score
# (latest created_on, ties broken by highest review_id), whether it was late,
# and by how many days (negative or 0 means on time).
# Same delivered-order filter and state handling as late_share.
REVIEWED_ORDERS = """
    WITH latest_review AS (
        SELECT DISTINCT ON (order_id) order_id, score
        FROM reviews
        ORDER BY order_id, created_on DESC, review_id DESC
    ),
    reviewed AS (
        SELECT
            o.delivered_at::date > o.estimated_delivery_date AS is_late,
            CASE WHEN o.delivered_at::date > o.estimated_delivery_date
                 THEN 'Late' ELSE 'On time' END AS timeliness,
            o.delivered_at::date - o.estimated_delivery_date AS days_late,
            lr.score
        FROM orders AS o
        JOIN latest_review AS lr ON lr.order_id = o.order_id
        LEFT JOIN customers AS c ON c.customer_id = o.customer_id
        WHERE o.status = 'delivered'
          AND o.delivered_at IS NOT NULL
          AND (CAST(:state AS text) IS NULL OR c.state = CAST(:state AS text))
    )
"""


def review_score(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """Average review score for on-time versus late orders (Q3).

    Over delivered orders with a review, counting each order's latest review
    once (latest created_on, ties broken by highest review_id). Late: delivered
    after the estimated delivery date by calendar day; otherwise on time.
    `state` is a customer state code such as 'SP'; None means all states. It
    is passed to the query as a parameter.

    Returns two rows, "On time" then "Late": timeliness, reviewed_orders,
    avg_review_score (1-5). A group with no reviewed orders has no row (an
    unknown state returns no rows); the screen then shows a short note.
    """
    sql = REVIEWED_ORDERS + """
        SELECT
            timeliness,
            COUNT(*) AS reviewed_orders,
            AVG(score) AS avg_review_score
        FROM reviewed
        GROUP BY is_late, timeliness
        ORDER BY is_late  -- false sorts first: "On time", then "Late"
    """
    return read_sql(engine, sql, {"state": state})


def one_star_share(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """Share of on-time versus late orders whose review is 1 star (Q4).

    Same orders and latest-review rule as review_score. Share = orders whose
    review score is 1 / orders with a review x 100, per group. `state` is a
    customer state code such as 'SP'; None means all states. It is passed to
    the query as a parameter.

    Returns two rows, "On time" then "Late": timeliness, reviewed_orders,
    one_star_orders, one_star_share_pct (0-100). A group with no reviewed
    orders has no row (an unknown state returns no rows); the screen then
    shows a short note.
    """
    sql = REVIEWED_ORDERS + """
        SELECT
            timeliness,
            COUNT(*) AS reviewed_orders,
            COUNT(*) FILTER (WHERE score = 1) AS one_star_orders,
            100.0 * COUNT(*) FILTER (WHERE score = 1) / COUNT(*) AS one_star_share_pct
        FROM reviewed
        GROUP BY is_late, timeliness
        ORDER BY is_late  -- false sorts first: "On time", then "Late"
    """
    return read_sql(engine, sql, {"state": state})


LATENESS_BANDS = ["On time", "1–3 days late", "4–7 days late", "More than 7 days late"]


def score_by_band(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """Average review score by how late the order arrived (Q5).

    Same orders and latest-review rule as review_score. Days late = delivery
    date minus estimated delivery date. Bands: on time (0 or less), 1–3,
    4–7, and more than 7 days late. `state` is a customer state code such as
    'SP'; None means all states. It is passed to the query as a parameter.

    Returns one row per band, in LATENESS_BANDS order: band, reviewed_orders,
    avg_review_score (1-5). A band with no reviewed orders has no row.
    """
    # The query numbers the bands 0-3 (their place in LATENESS_BANDS); the
    # labels come from LATENESS_BANDS so the screen and the query cannot drift.
    sql = REVIEWED_ORDERS + """
        SELECT
            CASE WHEN days_late <= 0 THEN 0
                 WHEN days_late <= 3 THEN 1
                 WHEN days_late <= 7 THEN 2
                 ELSE 3 END AS band_index,
            COUNT(*) AS reviewed_orders,
            AVG(score) AS avg_review_score
        FROM reviewed
        GROUP BY band_index
        ORDER BY band_index
    """
    frame = read_sql(engine, sql, {"state": state})
    frame.insert(0, "band", [LATENESS_BANDS[i] for i in frame["band_index"]])
    return frame.drop(columns="band_index")


# The database holds only two-letter state codes (customers.state), so the
# full names shown on screen come from this table of Brazil's 27 states.
STATE_NAMES = {
    "AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá",
    "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo",
    "GO": "Goiás", "MA": "Maranhão", "MG": "Minas Gerais", "MS": "Mato Grosso do Sul",
    "MT": "Mato Grosso", "PA": "Pará", "PB": "Paraíba", "PE": "Pernambuco",
    "PI": "Piauí", "PR": "Paraná", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RO": "Rondônia", "RR": "Roraima", "RS": "Rio Grande do Sul", "SC": "Santa Catarina",
    "SE": "Sergipe", "SP": "São Paulo", "TO": "Tocantins",
}

# Delivered and late orders per customer state; the rankings add their own
# filter, order and limit. Ties break on the state code so the top five is stable.
STATE_COUNTS = """
    SELECT
        c.state,
        COUNT(*) AS delivered_orders,
        COUNT(*) FILTER (WHERE o.delivered_at::date > o.estimated_delivery_date) AS late_orders
    FROM orders AS o
    JOIN customers AS c ON c.customer_id = o.customer_id
    WHERE o.status = 'delivered'
      AND o.delivered_at IS NOT NULL
    GROUP BY c.state
"""


def _with_state_names(frame: pd.DataFrame) -> pd.DataFrame:
    frame.insert(1, "state_name", frame["state"].map(STATE_NAMES))
    return frame


def state_late_share(engine: sqlalchemy.Engine) -> pd.DataFrame:
    """The five customer states with the highest late share (Q6).

    Over delivered orders (status 'delivered' with a delivery date), per
    customer state, among states with at least 300 delivered orders. Late:
    delivered after the estimated delivery date by calendar day. All states
    only: screen 3 has no filter.

    Returns five rows, highest late share first: state (code such as 'AL'),
    state_name (full name such as 'Alagoas'), delivered_orders, late_orders,
    late_share_pct (0-100).
    """
    sql = f"""
        SELECT state, delivered_orders, late_orders,
               100.0 * late_orders / delivered_orders AS late_share_pct
        FROM ({STATE_COUNTS}) AS per_state
        WHERE delivered_orders >= 300
        ORDER BY late_share_pct DESC, state
        LIMIT 5
    """
    return _with_state_names(read_sql(engine, sql))


def state_late_count(engine: sqlalchemy.Engine) -> pd.DataFrame:
    """The five customer states with the most late deliveries (Q7).

    Over delivered orders (status 'delivered' with a delivery date), per
    customer state, every state eligible. Late: delivered after the estimated
    delivery date by calendar day. All states only: screen 3 has no filter.

    Returns five rows, most late orders first: state (code such as 'SP'),
    state_name (full name such as 'São Paulo'), late_orders.
    """
    sql = f"""
        SELECT state, late_orders
        FROM ({STATE_COUNTS}) AS per_state
        ORDER BY late_orders DESC, state
        LIMIT 5
    """
    return _with_state_names(read_sql(engine, sql))
