"""Figures from dashboard/metrics.py, checked against independent SQL and the spec."""

from conftest import scalar
import pandas as pd
from sqlalchemy import text

from dashboard.metrics import (
    LATENESS_BANDS,
    days_late,
    late_share,
    monthly_late_share,
    normal_month_late_share,
    one_star_share,
    review_score,
    score_by_band,
)

# Independent road: count late orders with a CASE inside one pass over orders,
# and pick the state's customers with a subquery instead of a join.
INDEPENDENT_LATE = """
    SELECT SUM(CASE WHEN delivered_at::date > estimated_delivery_date THEN 1 ELSE 0 END)
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
"""
INDEPENDENT_DELIVERED = """
    SELECT COUNT(*) FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
"""
IN_SAO_PAULO = " AND customer_id IN (SELECT customer_id FROM customers WHERE state = 'SP')"


def test_ac2_late_share_reconciles(engine):
    row = late_share(engine).iloc[0]
    late = scalar(engine, INDEPENDENT_LATE)
    delivered = scalar(engine, INDEPENDENT_DELIVERED)
    assert int(row["late_orders"]) == int(late)
    assert int(row["delivered_orders"]) == int(delivered)
    assert round(float(row["late_share_pct"]), 2) == round(100 * late / delivered, 2)


def test_ac2_late_share_shows(engine):
    row = late_share(engine).iloc[0]
    assert int(row["late_orders"]) == 6534
    assert int(row["delivered_orders"]) == 96470
    assert round(float(row["late_share_pct"]), 2) == 6.77


def test_ac13_sao_paulo_late_share_reconciles(engine):
    row = late_share(engine, state="SP").iloc[0]
    late = scalar(engine, INDEPENDENT_LATE + IN_SAO_PAULO)
    delivered = scalar(engine, INDEPENDENT_DELIVERED + IN_SAO_PAULO)
    assert int(row["late_orders"]) == int(late)
    assert int(row["delivered_orders"]) == int(delivered)
    assert round(float(row["late_share_pct"]), 2) == round(100 * late / delivered, 2)


def test_ac13_sao_paulo_late_share_shows(engine):
    row = late_share(engine, state="SP").iloc[0]
    assert int(row["late_orders"]) == 1820
    assert int(row["delivered_orders"]) == 40494
    assert round(float(row["late_share_pct"]), 2) == 4.49


# Independent road for days late: the database only lists each late order's
# days late (no join; the São Paulo tests add IN_SAO_PAULO's subquery), and
# pandas finds the median and 90th percentile itself (linear interpolation,
# the same rule as Postgres percentile_cont).
INDEPENDENT_DAYS_LATE = """
    SELECT delivered_at::date - estimated_delivery_date AS days_late
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND delivered_at::date > estimated_delivery_date
"""


def _independent_days_late(engine, extra: str = "") -> pd.Series:
    with engine.connect() as conn:
        return pd.read_sql(text(INDEPENDENT_DAYS_LATE + extra), conn)["days_late"]


def test_ac3_days_late_reconciles(engine):
    row = days_late(engine).iloc[0]
    values = _independent_days_late(engine)
    assert int(row["late_orders"]) == len(values)
    assert float(row["median_days_late"]) == float(values.quantile(0.5))
    assert float(row["p90_days_late"]) == float(values.quantile(0.9))


def test_ac3_days_late_shows(engine):
    row = days_late(engine).iloc[0]
    assert float(row["median_days_late"]) == 7
    assert float(row["p90_days_late"]) == 22


def test_ac13_sao_paulo_days_late_reconciles(engine):
    row = days_late(engine, state="SP").iloc[0]
    values = _independent_days_late(engine, IN_SAO_PAULO)
    assert int(row["late_orders"]) == len(values)
    assert float(row["median_days_late"]) == float(values.quantile(0.5))
    assert float(row["p90_days_late"]) == float(values.quantile(0.9))


def test_ac13_sao_paulo_days_late_shows(engine):
    row = days_late(engine, state="SP").iloc[0]
    assert float(row["median_days_late"]) == 5
    assert float(row["p90_days_late"]) == 17


# Independent road for reviews: pick each order's latest review with NOT EXISTS
# (no later review, or a same-time review with a higher id) instead of ranking,
# select on-time or late orders with a WHERE clause instead of grouping, and
# let the database return each group's single number.
REVIEWED = """
    FROM orders AS o
    JOIN reviews AS r ON r.order_id = o.order_id
    WHERE o.status = 'delivered' AND o.delivered_at IS NOT NULL
      AND NOT EXISTS (
          SELECT 1 FROM reviews AS r2
          WHERE r2.order_id = r.order_id
            AND (r2.created_on > r.created_on
                 OR (r2.created_on = r.created_on AND r2.review_id > r.review_id))
      )
"""
ON_TIME = " AND o.delivered_at::date <= o.estimated_delivery_date"
LATE = " AND o.delivered_at::date > o.estimated_delivery_date"
O_IN_SAO_PAULO = " AND o.customer_id IN (SELECT customer_id FROM customers WHERE state = 'SP')"


def _group(frame: pd.DataFrame, timeliness: str) -> pd.Series:
    rows = frame[frame["timeliness"] == timeliness]
    assert len(rows) == 1, f"expected one {timeliness!r} row"
    return rows.iloc[0]


def _check_review_score(engine, frame: pd.DataFrame, extra: str = "") -> None:
    for timeliness, condition in (("On time", ON_TIME), ("Late", LATE)):
        row = _group(frame, timeliness)
        where = REVIEWED + condition + extra
        assert int(row["reviewed_orders"]) == int(scalar(engine, "SELECT COUNT(*)" + where))
        independent = scalar(engine, "SELECT AVG(r.score)" + where)
        assert round(float(row["avg_review_score"]), 4) == round(float(independent), 4)


def test_ac4_review_score_reconciles(engine):
    _check_review_score(engine, review_score(engine))


def test_ac4_review_score_shows(engine):
    frame = review_score(engine)
    on_time, late = _group(frame, "On time"), _group(frame, "Late")
    assert int(on_time["reviewed_orders"]) == 89443
    assert int(late["reviewed_orders"]) == 6381
    assert round(float(on_time["avg_review_score"]), 2) == 4.29
    assert round(float(late["avg_review_score"]), 2) == 2.27


def test_ac5_one_star_reconciles(engine):
    frame = one_star_share(engine)
    for timeliness, condition in (("On time", ON_TIME), ("Late", LATE)):
        row = _group(frame, timeliness)
        where = REVIEWED + condition
        reviewed = scalar(engine, "SELECT COUNT(*)" + where)
        one_star = scalar(engine, "SELECT COUNT(*)" + where + " AND r.score = 1")
        assert int(row["reviewed_orders"]) == int(reviewed)
        assert int(row["one_star_orders"]) == int(one_star)
        assert round(float(row["one_star_share_pct"]), 4) == round(100 * one_star / reviewed, 4)


def test_ac5_one_star_shows(engine):
    frame = one_star_share(engine)
    assert round(float(_group(frame, "On time")["one_star_share_pct"]), 1) == 6.6
    assert round(float(_group(frame, "Late")["one_star_share_pct"]), 1) == 53.8


def test_ac13_sao_paulo_review_score_reconciles(engine):
    _check_review_score(engine, review_score(engine, state="SP"), O_IN_SAO_PAULO)


def test_ac13_sao_paulo_review_score_shows(engine):
    frame = review_score(engine, state="SP")
    assert round(float(_group(frame, "On time")["avg_review_score"]), 2) == 4.32
    assert round(float(_group(frame, "Late")["avg_review_score"]), 2) == 2.55


# Independent road for the lateness bands: the same NOT EXISTS latest-review
# road as above, with each band picked by its own WHERE clause on days late
# instead of a CASE and GROUP BY.
DAYS_LATE = "(o.delivered_at::date - o.estimated_delivery_date)"
BAND_CONDITIONS = {
    "On time": f" AND {DAYS_LATE} <= 0",
    "1–3 days late": f" AND {DAYS_LATE} BETWEEN 1 AND 3",
    "4–7 days late": f" AND {DAYS_LATE} BETWEEN 4 AND 7",
    "More than 7 days late": f" AND {DAYS_LATE} > 7",
}


def _check_score_by_band(engine, frame: pd.DataFrame, extra: str = "") -> None:
    assert list(frame["band"]) == LATENESS_BANDS
    for _, row in frame.iterrows():
        where = REVIEWED + BAND_CONDITIONS[row["band"]] + extra
        assert int(row["reviewed_orders"]) == int(scalar(engine, "SELECT COUNT(*)" + where))
        independent = scalar(engine, "SELECT AVG(r.score)" + where)
        assert round(float(row["avg_review_score"]), 4) == round(float(independent), 4)


def test_ac6_score_by_band_reconciles(engine):
    _check_score_by_band(engine, score_by_band(engine))


def test_ac6_score_by_band_shows(engine):
    frame = score_by_band(engine)
    assert list(frame["band"]) == LATENESS_BANDS
    assert [round(float(x), 2) for x in frame["avg_review_score"]] == [4.29, 3.29, 2.11, 1.70]


def test_ac13_sao_paulo_score_by_band_reconciles(engine):
    _check_score_by_band(engine, score_by_band(engine, state="SP"), O_IN_SAO_PAULO)


# Independent road for the monthly late share: name each month with to_char
# instead of date_trunc, count late orders with a CASE, pick the state's
# customers with a subquery instead of a join, and let pandas apply the
# thin-month rule, take the median and pick the three worst months itself.
INDEPENDENT_MONTHLY = """
    SELECT to_char(ordered_at, 'YYYY-MM') AS month,
           COUNT(*) AS delivered_orders,
           SUM(CASE WHEN delivered_at::date > estimated_delivery_date THEN 1 ELSE 0 END) AS late_orders
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
"""
ANALYSIS_MONTHS = [p.strftime("%Y-%m") for p in pd.period_range("2024-01", "2025-08", freq="M")]
THIN_BELOW = 30  # spec: a month with fewer than 30 delivered orders is thin


def _in_state(state: str) -> str:
    return f" AND customer_id IN (SELECT customer_id FROM customers WHERE state = '{state}')"


def _independent_monthly(engine, state: str | None = None) -> pd.DataFrame:
    sql = INDEPENDENT_MONTHLY + (_in_state(state) if state else "") + " GROUP BY 1"
    with engine.connect() as conn:
        frame = pd.read_sql(text(sql), conn).set_index("month")
    frame = frame.reindex(ANALYSIS_MONTHS, fill_value=0)  # a month with no orders is still on the axis
    frame["thin"] = frame["delivered_orders"] < THIN_BELOW
    full = ~frame["thin"]
    frame["late_share_pct"] = (100 * frame["late_orders"] / frame["delivered_orders"]).where(full)
    return frame


def _months(frame: pd.DataFrame) -> list[str]:
    return [pd.Timestamp(m).strftime("%Y-%m") for m in frame["month"]]


def _highlighted(frame: pd.DataFrame) -> dict[str, float]:
    """The highlighted months and their late shares, rounded as the screen shows them."""
    rows = frame[frame["highlighted"].astype(bool)]
    return {m: round(float(p), 1) for m, p in zip(_months(rows), rows["late_share_pct"])}


def _check_monthly(engine, state: str | None = None) -> None:
    frame = monthly_late_share(engine, state=state)
    normal = normal_month_late_share(engine, state=state).iloc[0]
    expected = _independent_monthly(engine, state)

    assert _months(frame) == ANALYSIS_MONTHS
    assert [int(n) for n in frame["delivered_orders"]] == list(expected["delivered_orders"])
    assert [int(n) for n in frame["late_orders"]] == list(expected["late_orders"])
    assert [bool(t) for t in frame["thin"]] == list(expected["thin"])
    assert list(frame["late_share_pct"].astype(float).round(4).fillna(-1)) == list(
        expected["late_share_pct"].round(4).fillna(-1)
    )

    full = expected["late_share_pct"].dropna()
    assert int(normal["months_counted"]) == len(full)
    independent_normal = full.median()
    assert round(float(normal["normal_month_pct"]), 4) == round(float(independent_normal), 4)
    assert list(frame["gap_pp"].astype(float).round(4).fillna(-1)) == list(
        (expected["late_share_pct"] - independent_normal).round(4).fillna(-1)
    )

    # Worst three: highest unrounded share, ties by month ascending.
    worst = sorted(full.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    highlighted = [m for m, h in zip(_months(frame), frame["highlighted"]) if bool(h)]
    assert highlighted == sorted(m for m, _ in worst)


def test_ac9_monthly_late_reconciles(engine):
    _check_monthly(engine)


def test_ac9_monthly_late_shows(engine):
    frame = monthly_late_share(engine)
    normal = normal_month_late_share(engine).iloc[0]
    assert _months(frame) == ANALYSIS_MONTHS
    assert not frame["thin"].astype(bool).any()
    assert int(normal["months_counted"]) == 20
    assert round(float(normal["normal_month_pct"]), 2) == 4.44
    assert _highlighted(frame) == {"2024-11": 12.4, "2025-02": 14.1, "2025-03": 19.0}


def test_ac13_sao_paulo_monthly_late_reconciles(engine):
    _check_monthly(engine, "SP")


def test_ac13_sao_paulo_monthly_late_shows(engine):
    frame = monthly_late_share(engine, state="SP")
    normal = normal_month_late_share(engine, state="SP").iloc[0]
    assert _months(frame) == ANALYSIS_MONTHS
    assert frame["late_share_pct"].notna().all()
    assert round(float(normal["normal_month_pct"]), 2) == 3.26


def test_ac14_ceara_monthly_late_reconciles(engine):
    _check_monthly(engine, "CE")


def test_ac14_ceara_thin_months_show(engine):
    frame = monthly_late_share(engine, state="CE")
    normal = normal_month_late_share(engine, state="CE").iloc[0]
    assert _months(frame) == ANALYSIS_MONTHS
    thin = frame[frame["thin"].astype(bool)]
    assert _months(thin) == ["2024-01", "2024-02", "2024-03"]
    assert [int(n) for n in thin["delivered_orders"]] == [8, 13, 26]
    assert thin["late_share_pct"].isna().all()  # "too few orders", no value
    assert int(normal["months_counted"]) == 17
    assert round(float(normal["normal_month_pct"]), 2) == 4.76
    assert _highlighted(frame) == {"2024-11": 26.2, "2025-02": 39.3, "2025-03": 50.5}


def test_ac14_sergipe_has_no_full_month(engine):
    frame = monthly_late_share(engine, state="SE")
    normal = normal_month_late_share(engine, state="SE").iloc[0]
    assert _months(frame) == ANALYSIS_MONTHS
    assert frame["thin"].astype(bool).all()
    assert frame["late_share_pct"].isna().all()
    assert not frame["highlighted"].astype(bool).any()
    assert int(normal["months_counted"]) == 0
    assert pd.isna(normal["normal_month_pct"])  # the screen shows a short note instead
