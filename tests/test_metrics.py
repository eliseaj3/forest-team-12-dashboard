"""Figures from dashboard/metrics.py, checked against independent SQL and the spec."""

from conftest import scalar
import pandas as pd
from sqlalchemy import text

from dashboard.metrics import days_late, late_share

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
