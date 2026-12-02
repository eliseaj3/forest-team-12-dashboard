"""The dashboard's screens. Run it with:  streamlit run streamlit_app.py

Screens read the existing database metrics and use the shared chart style.
The remaining analysis screens are completed in their own Issues.

Rule for a public app on a shared login: no box where a viewer can type SQL.
Filters (dropdowns, sliders, dates) pass values to the queries as parameters.
"""

import pandas as pd
import streamlit as st

from dashboard import charts, db, metrics

st.set_page_config(page_title="Tucana delivery promises", layout="wide")

SCREENS = [
    "Promise Reliability",
    "Customer Impact",
    "State Priorities",
    "Seasonal Planning",
]
SCREEN_ISSUES = {
    "Customer Impact": "Issue #21",
    "Seasonal Planning": "Issues #23 and #24",
}
FULL_PERIOD = "4 Sep 2023–17 Oct 2025"
SCOPE = (
    f"Historical database results · {FULL_PERIOD} · All states · "
    "delivered orders with an actual delivery date."
)


# Cached for ten minutes: every viewer shares one answer instead of each
# sending the same query to the server.
@st.cache_data(ttl=600)
def load_reliability(state=None):
    return metrics.late_share(db.get_engine(), state=state)


@st.cache_data(ttl=600)
def load_delays(state=None):
    return metrics.days_late(db.get_engine(), state=state)


@st.cache_data(ttl=600)
def load_state_rates():
    return metrics.state_late_share(db.get_engine())


@st.cache_data(ttl=600)
def load_state_counts():
    return metrics.state_late_count(db.get_engine())


def promise_reliability():
    st.title("Promise Reliability")
    counts = load_reliability().dropna(
        subset=["delivered_orders", "late_orders", "late_share_pct"]
    )
    if counts.empty:
        charts.nothing_to_show("delivered orders")
        return
    counts = counts.iloc[0]
    delivered = int(counts["delivered_orders"])
    if delivered == 0:
        charts.nothing_to_show("delivered orders")
        return

    late = int(counts["late_orders"])
    # Metrics return percentages on a 0–100 scale; chart helpers use fractions.
    share = float(counts["late_share_pct"]) / 100
    charts.headline(
        f"{share:.2%} of delivered orders missed the promised date.", SCOPE,
    )
    tiles = [
        {"label": "Late share", "value": share, "kind": "percent_precise",
         "comparison": f"vs {1-share:.2%} on time"},
    ]
    delays = load_delays().dropna(
        subset=["late_orders", "median_days_late", "p90_days_late"]
    )
    has_delays = not delays.empty and int(delays.iloc[0]["late_orders"]) > 0
    if has_delays:
        delays = delays.iloc[0]
        median = float(delays["median_days_late"])
        p90 = float(delays["p90_days_late"])
        median_text = charts.fmt(median, "days")
        p90_text = charts.fmt(p90, "days")
        tiles.extend([
            {"label": "Median days late", "value": median, "kind": "days",
             "comparison": f"vs {p90_text} at the 90th percentile · late orders only"},
            {"label": "90th-percentile days late", "value": p90, "kind": "days",
             "comparison": f"vs {median_text} median · late orders only"},
        ])
    charts.kpi_row(tiles)
    charts.headline(
        f"Q1 · {late:,} of {delivered:,} delivered orders are late.",
        f"{SCOPE} Arriving on the promised day is on time.",
    )
    st.write(
        "Orders without an actual delivery date are excluded because "
        "lateness cannot be judged."
    )
    if not has_delays:
        charts.nothing_to_show("late-order delay measures")
        return

    charts.headline(
        f"Q2 · Median delay is {median_text}; "
        f"the 90th-percentile delay is {p90_text}.",
        f"{SCOPE} Late orders only; calendar days past the promised date.",
    )
    comparison = pd.DataFrame({
        "measure": ["Median delay", "90th-percentile delay"],
        "days": [median, p90],
    })
    charts.show(charts.ordered_bar(
        comparison, "measure", "days", "days", height=230,
        colors={"90th-percentile delay": charts.ACCENT},
    ))
    st.markdown(
        f"**Median — {median_text}:** the middle of the late-order delay distribution."
    )
    st.markdown(
        f"**90th percentile — {p90_text}:** about 90% of late orders are no more "
        f"than {p90_text} late; about 10% are later."
    )
    st.caption("The chart measures days past the promise. It does not set a service target.")


def state_priorities():
    st.title("State Priorities")
    rate = load_state_rates().copy()
    count = load_state_counts().copy()
    totals = load_reliability().dropna(
        subset=["delivered_orders", "late_orders", "late_share_pct"]
    )
    if rate.empty or count.empty or totals.empty:
        charts.nothing_to_show("state rankings")
        return
    totals = totals.iloc[0]
    total_late = int(totals["late_orders"])
    if int(totals["delivered_orders"]) == 0 or total_late == 0:
        charts.nothing_to_show("late deliveries by state")
        return

    # Ranking percentages use 0–100; the shared chart helpers use fractions.
    rate["late_share"] = rate["late_share_pct"] / 100
    overall = float(totals["late_share_pct"]) / 100
    shared = set(rate["state"]) & set(count["state"])
    rate_lead, count_lead = rate.iloc[0], count.iloc[0]
    if shared:
        takeaway = (
            f"{len(shared)} states appear in both top-five rankings; "
            "investigate reliability and scale together."
        )
    else:
        takeaway = (
            "The two top-five rankings share no state: smaller states lead on late rate; "
            "larger states hold most late orders."
        )
    charts.headline(
        takeaway,
        f"Q6–Q7 · Historical database results · {FULL_PERIOD} · "
        "Delivered orders with an actual delivery date; customer state.",
    )
    charts.kpi_row([
        {"label": f"Highest late rate · {rate_lead['state_name']}",
         "value": rate_lead["late_share"], "kind": "percent",
         "comparison": f"vs {overall:.1%} overall · states with ≥300 delivered orders"},
        {"label": f"Most late deliveries · {count_lead['state_name']}",
         "value": count_lead["late_orders"], "kind": "count",
         "comparison": f"of {total_late:,} late deliveries overall "
                       f"({count_lead['late_orders'] / total_late:.1%})"},
        {"label": "States shared by both lists", "value": len(shared), "kind": "count",
         "comparison": "out of 5 possible shared states · historical database results"},
    ])
    left, right = st.columns(2, gap="large")
    focus_states = shared | {rate_lead["state"], count_lead["state"]}
    for column, data, question, value, kind in [
        (left, rate, "Q6", "late_share", "percent"),
        (right, count, "Q7", "late_orders", "count"),
    ]:
        with column:
            if question == "Q6":
                charts.headline(
                    f"Q6 · {rate_lead['state_name']} leads at {rate_lead['late_share']:.1%} late.",
                    f"{FULL_PERIOD}; at least 300 delivered orders per state; top five late rates.",
                )
            else:
                charts.headline(
                    f"Q7 · {count_lead['state_name']} has {count_lead['late_orders']:,} late deliveries.",
                    f"{FULL_PERIOD}; all states eligible; top five late counts.",
                )
            data["label"] = data.apply(
                lambda row: f"{row['state_name']}<br>"
                + (f"{row['delivered_orders']:,} delivered" if question == "Q6"
                   else f"{row['late_orders'] / total_late:.1%} of all late")
                + ("<br>In both top fives" if row["state"] in shared else ""),
                axis=1,
            )
            colors = {
                row.label: charts.ACCENT if row.state in focus_states else charts.NEUTRAL
                for row in data.itertuples()
            }
            charts.show(charts.ordered_bar(
                data, "label", value, kind, colors=colors, height=400,
                reference=(overall, f"Overall {overall:.1%}") if question == "Q6" else None,
            ))
    shared_names = ", ".join(metrics.STATE_NAMES[state] for state in sorted(shared))
    st.info("Shared states: " + (shared_names or "None — the two top-five lists do not overlap."))
    st.caption(
        "These rankings identify investigation priorities. They do not establish the cause "
        "of delays or prove that additional capacity is the solution."
    )


def placeholder(screen):
    """Keep upcoming team work separate from the completed reliability screen."""
    st.title(screen)
    st.info(
        f"Placeholder — {screen} will be implemented in "
        f"{SCREEN_ISSUES[screen]}. Figures are not available on this screen yet."
    )


screen = st.sidebar.radio("Navigation", SCREENS, key="screen")
if screen == "Promise Reliability":
    st.sidebar.caption(
        f"All states · Full historical period: {FULL_PERIOD}. "
        "These are historical orders, not current performance."
    )
    promise_reliability()
elif screen == "State Priorities":
    st.sidebar.caption(f"All states ranked · Full historical period: {FULL_PERIOD}.")
    state_priorities()
else:
    placeholder(screen)
