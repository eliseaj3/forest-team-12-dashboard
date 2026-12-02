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


THIN_MONTH_BELOW = 30  # a month with fewer delivered orders than this is thin
HIGHLIGHTED_MONTHS = 3


def _monthly_counts(engine: sqlalchemy.Engine, state: str | None) -> pd.DataFrame:
    """Delivered and late orders for each of the 20 analysis months, with the thin rule.

    The month list comes from generate_series, so a month with no orders in
    the chosen state still gets a row (0 orders, thin). Same delivered-order
    filter and state handling as late_share.
    """
    # Analysis window, Jan 2024 to Aug 2025: the month list runs to the first
    # of August; the order filter stops before 1 September so all of August counts.
    sql = """
        WITH months AS (
            SELECT generate_series(DATE '2024-01-01', DATE '2025-08-01', INTERVAL '1 month')::date AS month
        ),
        delivered AS (
            SELECT date_trunc('month', o.ordered_at)::date AS month,
                   o.delivered_at::date > o.estimated_delivery_date AS is_late
            FROM orders AS o
            LEFT JOIN customers AS c ON c.customer_id = o.customer_id
            WHERE o.status = 'delivered'
              AND o.delivered_at IS NOT NULL
              AND o.ordered_at >= DATE '2024-01-01'
              AND o.ordered_at < DATE '2025-09-01'
              AND (CAST(:state AS text) IS NULL OR c.state = CAST(:state AS text))
        )
        SELECT m.month,
               COUNT(d.month) AS delivered_orders,
               COUNT(*) FILTER (WHERE d.is_late) AS late_orders
        FROM months AS m
        LEFT JOIN delivered AS d ON d.month = m.month
        GROUP BY m.month
        ORDER BY m.month
    """
    frame = read_sql(engine, sql, {"state": state})
    frame["month"] = pd.to_datetime(frame["month"])
    frame["thin"] = frame["delivered_orders"] < THIN_MONTH_BELOW
    # Thin months get no share (NaN): the screen shows "too few orders".
    share = 100.0 * frame["late_orders"] / frame["delivered_orders"]
    frame["late_share_pct"] = share.where(~frame["thin"])
    return frame


def _median_full_month(frame: pd.DataFrame) -> float:
    """Median late share over the non-thin months; NaN when every month is thin."""
    return float(frame["late_share_pct"].median())  # median skips NaN


def monthly_late_share(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """Late share per order month (Q8), with each month's gap to the normal month.

    Analysis window: orders placed 2024-01-01 to 2025-08-31, the 20 full
    months. Delivered order and late as in late_share; order month is the
    calendar month of ordered_at. `state` is a customer state code such as
    'SP'; None means all states. It is passed to the query as a parameter.

    A thin month has fewer than 30 delivered orders (only possible with a
    state chosen): it has no late share, no gap, and is never highlighted.
    The normal month is the median of the non-thin months' late shares (see
    normal_month_late_share). The three highlighted months are the non-thin
    months with the highest unrounded late shares, ties by month ascending
    (fewer than three when fewer months are non-thin).

    Returns exactly 20 rows, in month order: month (first day of the month),
    delivered_orders, late_orders, thin (bool), late_share_pct (0-100; NaN
    when thin), gap_pp (late_share_pct minus the normal month, in percentage
    points; NaN when thin), highlighted (bool).
    """
    frame = _monthly_counts(engine, state)
    frame["gap_pp"] = frame["late_share_pct"] - _median_full_month(frame)
    # Highest share first, earlier month first on a tie; thin months have no
    # share, so dropna keeps them out of the running.
    worst = (
        frame.dropna(subset=["late_share_pct"])
        .sort_values(["late_share_pct", "month"], ascending=[False, True])
        .head(HIGHLIGHTED_MONTHS)
    )
    frame["highlighted"] = frame.index.isin(worst.index)
    return frame


def normal_month_late_share(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """The normal month (Q8): median of the monthly late shares, as a reference line.

    Same months, orders and thin-month rule as monthly_late_share; thin
    months are left out of the median. `state` is a customer state code such
    as 'SP'; None means all states. It is passed to the query as a parameter.

    Returns one row: months_counted (non-thin months, 0-20), normal_month_pct
    (0-100; NaN when no month has 30 or more delivered orders, and the
    screen then shows a short note in place of its charts).
    """
    frame = _monthly_counts(engine, state)
    return pd.DataFrame(
        {
            "months_counted": [int((~frame["thin"]).sum())],
            "normal_month_pct": [_median_full_month(frame)],
        }
    )
