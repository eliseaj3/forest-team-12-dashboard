"""Figures from dashboard/metrics.py, checked against independent SQL and the spec."""

from conftest import scalar
import numpy as np
import pandas as pd
from sqlalchemy import text

from dashboard.metrics import (
    LATENESS_BANDS,
    days_late,
    late_share,
    monthly_late_share,
    normal_month_late_share,
    one_star_share,
    promised_vs_actual_days,
    review_score,
    score_by_band,
    state_late_count,
    state_late_share,
    volume_change,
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
# Independent road for the state rankings: find each order's state with a
# correlated subquery instead of a join, count late orders with SUM(CASE)
# instead of FILTER, and let the database rank and cut to five itself.
INDEPENDENT_STATES = """
    SELECT
        state,
        COUNT(*) AS delivered_orders,
        SUM(CASE WHEN delivered_at::date > estimated_delivery_date THEN 1 ELSE 0 END) AS late_orders
    FROM (
        SELECT
            (SELECT c.state FROM customers AS c WHERE c.customer_id = o.customer_id) AS state,
            o.delivered_at,
            o.estimated_delivery_date
        FROM orders AS o
        WHERE o.status = 'delivered' AND o.delivered_at IS NOT NULL
    ) AS per_order
    GROUP BY state
"""


def _independent_states(engine, ranking: str) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(INDEPENDENT_STATES + ranking), conn)


def test_ac7_state_late_share_reconciles(engine):
    frame = state_late_share(engine)
    independent = _independent_states(
        engine,
        " HAVING COUNT(*) >= 300 ORDER BY 1.0 * SUM(CASE WHEN delivered_at::date"
        " > estimated_delivery_date THEN 1 ELSE 0 END) / COUNT(*) DESC LIMIT 5",
    )
    assert list(frame["state"]) == list(independent["state"])
    assert [int(x) for x in frame["delivered_orders"]] == [int(x) for x in independent["delivered_orders"]]
    assert [int(x) for x in frame["late_orders"]] == [int(x) for x in independent["late_orders"]]
    expected = 100 * independent["late_orders"] / independent["delivered_orders"]
    assert [round(float(x), 4) for x in frame["late_share_pct"]] == [round(float(x), 4) for x in expected]
    assert (frame["delivered_orders"] >= 300).all()


def test_ac7_state_late_share_shows(engine):
    frame = state_late_share(engine)
    assert list(frame["state_name"]) == ["Alagoas", "Maranhão", "Sergipe", "Piauí", "Ceará"]
    assert [round(float(x), 1) for x in frame["late_share_pct"]] == [21.4, 17.4, 15.2, 13.9, 13.8]


def test_ac8_state_late_count_reconciles(engine):
    frame = state_late_count(engine)
    independent = _independent_states(
        engine,
        " ORDER BY SUM(CASE WHEN delivered_at::date > estimated_delivery_date"
        " THEN 1 ELSE 0 END) DESC LIMIT 5",
    )
    assert list(frame["state"]) == list(independent["state"])
    assert [int(x) for x in frame["late_orders"]] == [int(x) for x in independent["late_orders"]]


def test_ac8_state_late_count_shows(engine):
    frame = state_late_count(engine)
    assert list(frame["state_name"]) == [
        "São Paulo", "Rio de Janeiro", "Minas Gerais", "Bahia", "Rio Grande do Sul",
    ]
    assert [int(x) for x in frame["late_orders"]] == [1820, 1495, 519, 396, 325]


# Independent road for monthly volume (#18): group orders by EXTRACT(YEAR/MONTH)
# on the orders table alone (state picked with a subquery, no join), then let
# pandas work out each month's change vs the previous 3 months and the
# thin-month rule (AC-14) itself.
WINDOW_MONTHS = [str(m) for m in pd.period_range("2024-01", "2025-08", freq="M")]
NOT_ENOUGH_HISTORY = ["2024-01", "2024-02", "2024-03"]
INDEPENDENT_MONTHLY_ORDERS = """
    SELECT EXTRACT(YEAR FROM ordered_at)::int AS yr,
           EXTRACT(MONTH FROM ordered_at)::int AS mo,
           COUNT(*) AS placed,
           SUM(CASE WHEN status = 'delivered' AND delivered_at IS NOT NULL
                    THEN 1 ELSE 0 END) AS delivered
    FROM orders
    WHERE ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
"""


def _in_state(code: str) -> str:
    return f" AND customer_id IN (SELECT customer_id FROM customers WHERE state = '{code}')"


def _by_month(frame: pd.DataFrame) -> pd.DataFrame:
    """The function's rows keyed by 'YYYY-MM', after checking all 20 months are there in order."""
    months = list(pd.to_datetime(frame["month"]).dt.strftime("%Y-%m"))
    assert months == WINDOW_MONTHS
    return frame.set_axis(months)


def _independent_volume(engine, extra: str = "", thin_rule: bool = False) -> pd.DataFrame:
    with engine.connect() as conn:
        raw = pd.read_sql(text(INDEPENDENT_MONTHLY_ORDERS + extra + " GROUP BY yr, mo"), conn)
    raw.index = [f"{y}-{m:02d}" for y, m in zip(raw["yr"], raw["mo"])]
    monthly = raw[["placed", "delivered"]].reindex(WINDOW_MONTHS, fill_value=0)
    change = []
    for i in range(len(WINDOW_MONTHS)):
        span = monthly.iloc[max(i - 3, 0): i + 1]
        if i < 3 or (thin_rule and (span["delivered"] < 30).any()):
            change.append(float("nan"))
        else:
            prior = monthly["placed"].iloc[i - 3: i].mean()
            change.append((monthly["placed"].iloc[i] / prior - 1) * 100)
    monthly["change"] = change
    return monthly


def _check_volume(engine, frame: pd.DataFrame, extra: str = "", thin_rule: bool = False) -> None:
    rows = _by_month(frame)
    independent = _independent_volume(engine, extra, thin_rule)
    assert list(rows["orders_placed"].astype(int)) == list(independent["placed"].astype(int))
    assert list(rows["delivered_orders"].astype(int)) == list(independent["delivered"].astype(int))
    for month in WINDOW_MONTHS:
        ours, theirs = rows.at[month, "volume_change_pct"], independent.at[month, "change"]
        if pd.isna(theirs):
            assert pd.isna(ours), f"{month} should have no value"
        else:
            assert round(float(ours), 4) == round(float(theirs), 4), month


def test_ac1_volume_history_reconciles(engine):
    rows = _by_month(volume_change(engine))
    independent = _independent_volume(engine)
    assert list(rows["orders_placed"].astype(int)) == list(independent["placed"].astype(int))


def test_ac1_volume_history_shows(engine):
    rows = _by_month(volume_change(engine))
    for month in NOT_ENOUGH_HISTORY:
        assert pd.isna(rows.at[month, "volume_change_pct"])
        assert rows.at[month, "note"] == "not enough history"
    assert round(float(rows.at["2024-04", "volume_change_pct"])) == 37
    assert round(float(rows.at["2024-11", "volume_change_pct"])) == 71


def test_ac10_volume_change_reconciles(engine):
    _check_volume(engine, volume_change(engine))


def test_ac10_volume_change_shows(engine):
    rows = _by_month(volume_change(engine))
    assert round(float(rows.at["2024-11", "volume_change_pct"])) == 71
    assert round(float(rows.at["2025-02", "volume_change_pct"])) == -1
    assert round(float(rows.at["2025-03", "volume_change_pct"])) == 10


def test_ac13_sao_paulo_volume_change_reconciles(engine):
    _check_volume(engine, volume_change(engine, state="SP"), IN_SAO_PAULO, thin_rule=True)


def test_ac14_ceara_volume_change_thin_months(engine):
    frame = volume_change(engine, state="CE")
    _check_volume(engine, frame, _in_state("CE"), thin_rule=True)
    rows = _by_month(frame)
    assert list(rows.loc[NOT_ENOUGH_HISTORY, "delivered_orders"].astype(int)) == [8, 13, 26]
    assert list(rows.loc[NOT_ENOUGH_HISTORY, "note"]) == ["too few orders"] * 3
    assert rows.loc["2024-01":"2024-06", "volume_change_pct"].isna().all()
    assert round(float(rows.at["2024-07", "volume_change_pct"])) == 5


def test_ac14_sergipe_volume_change_no_months(engine):
    rows = _by_month(volume_change(engine, state="SE"))
    assert (rows["delivered_orders"] < 30).all()
    assert rows["volume_change_pct"].isna().all()
    assert (rows["note"] == "too few orders").all()


# --- Promised vs actual delivery days (Q10, AC-11, AC-13) ---------------------
# Independent road: let the database only count orders per month and number of
# days (a small histogram, months keyed by year and month number, the state's
# customers picked with a subquery), then let numpy take each month's median
# from those counts.
INDEPENDENT_DAY_COUNTS = """
    SELECT EXTRACT(YEAR FROM ordered_at)::int AS yr,
           EXTRACT(MONTH FROM ordered_at)::int AS mo,
           {days} AS days,
           COUNT(*) AS orders
    FROM orders
    WHERE status = 'delivered' AND delivered_at IS NOT NULL
      AND ordered_at >= '2024-01-01' AND ordered_at < '2025-09-01'
"""
PROMISED_DAYS = "estimated_delivery_date - CAST(ordered_at AS date)"
ACTUAL_DAYS = "CAST(delivered_at AS date) - CAST(ordered_at AS date)"


def _independent_medians(engine, days: str, extra: str = "") -> pd.Series:
    """Median of `days` per 'YYYY-MM' across the 20 window months (NaN for an empty month)."""
    sql = INDEPENDENT_DAY_COUNTS.format(days=days) + extra + " GROUP BY yr, mo, days"
    with engine.connect() as conn:
        counts = pd.read_sql(text(sql), conn)
    counts["month"] = [f"{y}-{m:02d}" for y, m in zip(counts["yr"], counts["mo"])]
    medians = {
        month: float(np.median(np.repeat(g["days"].to_numpy(), g["orders"].to_numpy())))
        for month, g in counts.groupby("month")
    }
    return pd.Series(medians).reindex(WINDOW_MONTHS)


def _check_delivery_days(engine, state: str | None = None) -> None:
    extra = _in_state(state) if state else ""
    rows = _by_month(promised_vs_actual_days(engine, state=state))
    expected_orders = scalar(
        engine, INDEPENDENT_DELIVERED + " AND ordered_at >= '2024-01-01'"
        " AND ordered_at < '2025-09-01'" + extra,
    )
    assert int(rows["delivered_orders"].sum()) == int(expected_orders)
    for column, days in [("median_promised_days", PROMISED_DAYS), ("median_actual_days", ACTUAL_DAYS)]:
        independent = _independent_medians(engine, days, extra)
        for month in WINDOW_MONTHS:
            ours, theirs = rows.at[month, column], independent[month]
            if pd.isna(theirs):
                assert pd.isna(ours), f"{column} {month} should have no value"
            else:
                assert float(ours) == float(theirs), f"{column} {month}"


def test_ac11_delivery_days_reconciles(engine):
    _check_delivery_days(engine)


def test_ac11_delivery_days_shows(engine):
    rows = _by_month(promised_vs_actual_days(engine))
    shown = {
        month: (float(rows.at[month, "median_promised_days"]), float(rows.at[month, "median_actual_days"]))
        for month in ["2024-10", "2024-11", "2025-02", "2025-03"]
    }
    assert shown == {
        "2024-10": (23, 10),  # the normal month before the peak
        "2024-11": (23, 13),
        "2025-02": (25, 14),
        "2025-03": (22, 13),
    }


def test_ac13_sao_paulo_delivery_days_reconciles(engine):
    _check_delivery_days(engine, "SP")


def test_ac14_ceara_delivery_days_thin_months(engine):
    # Spec, thin months: a month with fewer than 30 delivered orders in the
    # chosen state has no value on any screen 4 chart. Added in review of #47
    # with Henry Hubbard's approval.
    rows = _by_month(promised_vs_actual_days(engine, state="CE"))
    thin = rows.loc[NOT_ENOUGH_HISTORY]
    assert list(thin["delivered_orders"].astype(int)) == [8, 13, 26]
    assert thin["thin"].all()
    assert thin[["median_promised_days", "median_actual_days"]].isna().all().all()
    full = rows.drop(index=NOT_ENOUGH_HISTORY)
    assert not full["thin"].any()
    assert full[["median_promised_days", "median_actual_days"]].notna().all().all()
