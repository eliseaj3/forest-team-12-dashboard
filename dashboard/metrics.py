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
