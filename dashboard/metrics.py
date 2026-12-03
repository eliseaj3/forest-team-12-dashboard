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


THIN_MONTH_ORDERS = 30  # AC-14: a state-month with fewer delivered orders is thin


def volume_change(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """Orders placed per month and the change vs the previous 3 months (Q9).

    One row per order month, January 2024 to August 2025 (20 rows, oldest
    first, a month with no orders still listed with 0): month (first day of
    the month), orders_placed (all orders, any status), delivered_orders
    (status 'delivered' with a delivery date), volume_change_pct, note.

    volume_change_pct = (orders placed in the month / average orders placed
    in the 3 prior months - 1) x 100. It is empty (NaN) when the month has no
    value:
    - January-March 2024: the 3 prior months fall outside the window; note
      "not enough history" (AC-1).
    - With a state chosen (AC-14): a month with fewer than 30 delivered
      orders is thin, note "too few orders"; a month whose own or 3 prior
      months include a thin month has no value either.
    Otherwise note is empty.

    `state` is a customer state code such as 'SP'; None means all states
    (no thin months). It is passed to the query as a parameter.
    """
    # Every month of the window is listed (generate_series), so a state with no
    # orders in a month still gets a row with 0. The window functions look back
    # over the 3 prior months: their average orders placed, and the smallest
    # delivered count across them and the month itself (for the thin rule).
    sql = """
        WITH months AS (
            SELECT generate_series(DATE '2024-01-01', DATE '2025-08-01',
                                   INTERVAL '1 month')::date AS month
        ),
        counted AS (
            SELECT
                date_trunc('month', o.ordered_at)::date AS month,
                COUNT(*) AS orders_placed,
                COUNT(*) FILTER (WHERE o.status = 'delivered'
                                   AND o.delivered_at IS NOT NULL) AS delivered_orders
            FROM orders AS o
            LEFT JOIN customers AS c ON c.customer_id = o.customer_id
            WHERE o.ordered_at >= DATE '2024-01-01'
              AND o.ordered_at < DATE '2025-09-01'
              AND (CAST(:state AS text) IS NULL OR c.state = CAST(:state AS text))
            GROUP BY 1
        ),
        filled AS (
            SELECT
                m.month,
                COALESCE(x.orders_placed, 0) AS orders_placed,
                COALESCE(x.delivered_orders, 0) AS delivered_orders
            FROM months AS m
            LEFT JOIN counted AS x ON x.month = m.month
        ),
        windowed AS (
            SELECT
                *,
                ROW_NUMBER() OVER w AS month_number,
                AVG(orders_placed)
                    OVER (w ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS prior_avg,
                MIN(delivered_orders)
                    OVER (w ROWS BETWEEN 3 PRECEDING AND CURRENT ROW) AS min_delivered
            FROM filled
            WINDOW w AS (ORDER BY month)
        ),
        flagged AS (
            SELECT
                *,
                CAST(:state AS text) IS NOT NULL
                    AND delivered_orders < :thin AS is_thin,
                month_number <= 3
                    OR (CAST(:state AS text) IS NOT NULL AND min_delivered < :thin)
                    AS no_value
            FROM windowed
        )
        SELECT
            month,
            orders_placed,
            delivered_orders,
            CASE WHEN NOT no_value
                 THEN 100.0 * (orders_placed / NULLIF(prior_avg, 0) - 1)
            END AS volume_change_pct,
            CASE WHEN is_thin THEN 'too few orders'
                 WHEN no_value THEN 'not enough history'
            END AS note
        FROM flagged
        ORDER BY month
    """
    return read_sql(engine, sql, {"state": state, "thin": THIN_MONTH_ORDERS})


def eligible_states(engine: sqlalchemy.Engine) -> pd.DataFrame:
    """The customer states the state filter offers.

    Customer states with at least 300 delivered orders (status 'delivered'
    with a delivery date), the same cut-off as the state rankings.

    Returns one row per state, alphabetical by full name: state (code such
    as 'SP'), state_name (full name such as 'São Paulo').
    """
    sql = f"""
        SELECT state
        FROM ({STATE_COUNTS}) AS per_state
        WHERE delivered_orders >= 300
    """
    frame = _with_state_names(read_sql(engine, sql))
    return frame.sort_values("state_name").reset_index(drop=True)


def promised_vs_actual_days(engine: sqlalchemy.Engine, state: str | None = None) -> pd.DataFrame:
    """Median promised versus median actual delivery days per order month (Q10).

    Analysis window: orders placed 2024-01-01 to 2025-08-31, the 20 full
    months. Delivered order as in late_share (status 'delivered' with a
    delivery date); order month is the calendar month of ordered_at.
    Promised days = estimated_delivery_date - ordered_at (as a date); actual
    days = delivered_at (as a date) - ordered_at (as a date). Medians use
    percentile_cont, as days_late does. `state` is a customer state code such
    as 'SP'; None means all states. It is passed to the query as a parameter.

    A thin month has fewer than 30 delivered orders (only possible with a
    state chosen): it has no medians, as in monthly_late_share.

    Returns exactly 20 rows, in month order: month (first day of the month),
    delivered_orders, thin (bool), median_promised_days, median_actual_days
    (both NaN when thin, including a month with no delivered orders).
    """
    # Same month list and delivered-order filter as _monthly_counts. A date
    # minus a date is a whole number of days in Postgres. percentile_cont
    # skips the NULLs a month with no orders brings through the LEFT JOIN,
    # so that month's medians come back empty.
    sql = """
        WITH months AS (
            SELECT generate_series(DATE '2024-01-01', DATE '2025-08-01', INTERVAL '1 month')::date AS month
        ),
        delivered AS (
            SELECT date_trunc('month', o.ordered_at)::date AS month,
                   o.estimated_delivery_date - o.ordered_at::date AS promised_days,
                   o.delivered_at::date - o.ordered_at::date AS actual_days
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
               percentile_cont(0.5) WITHIN GROUP (ORDER BY d.promised_days) AS median_promised_days,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY d.actual_days) AS median_actual_days
        FROM months AS m
        LEFT JOIN delivered AS d ON d.month = m.month
        GROUP BY m.month
        ORDER BY m.month
    """
    frame = read_sql(engine, sql, {"state": state})
    frame["month"] = pd.to_datetime(frame["month"])
    frame.insert(2, "thin", frame["delivered_orders"] < THIN_MONTH_BELOW)
    # Thin months get no medians (NaN): the screen shows "too few orders".
    medians = ["median_promised_days", "median_actual_days"]
    frame[medians] = frame[medians].where(~frame["thin"], axis=0)
    return frame
