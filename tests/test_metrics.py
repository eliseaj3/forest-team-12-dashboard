"""Figures from dashboard/metrics.py, checked against independent SQL and the spec."""

from conftest import scalar
from dashboard.metrics import late_share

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
