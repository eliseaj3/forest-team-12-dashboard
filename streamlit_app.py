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
    "State Priorities": "Issue #22",
    "Seasonal Planning": "Issues #23 and #24",
}
FULL_PERIOD = "4 Sep 2023–17 Oct 2025"
ALL_STATES = "All states"
STATE_FILTER = "Customer state"
# Screens that carry the state filter; State Priorities always shows every state.
FILTERED_SCREENS = ["Promise Reliability", "Customer Impact", "Seasonal Planning"]


def scope_text(place):
    return (
        f"Historical database results · {FULL_PERIOD} · {place} · "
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
def load_states():
    return metrics.eligible_states(db.get_engine())


def state_filter():
    """Sidebar dropdown of the eligible states; returns (state code, place label).

    The choice is kept in session state so it survives a visit to a screen
    that has no filter (a widget forgets its value when it is not drawn).
    """
    states = load_states()
    names = [ALL_STATES] + list(states["state_name"])
    # A widget's own value is dropped when its screen has no filter, so the
    # last choice is restored from "chosen_state" when the widget returns.
    if "state_widget" not in st.session_state:
        st.session_state["state_widget"] = st.session_state.get("chosen_state", ALL_STATES)
    if st.session_state["state_widget"] not in names:
        st.session_state["state_widget"] = ALL_STATES
    chosen = st.sidebar.selectbox(STATE_FILTER, names, key="state_widget")
    st.session_state["chosen_state"] = chosen
    if chosen == ALL_STATES:
        return None, ALL_STATES
    code = states.loc[states["state_name"] == chosen, "state"].iloc[0]
    return code, chosen


def promise_reliability(state, place):
    scope = scope_text(place)
    st.title("Promise Reliability")
    counts = load_reliability(state).dropna(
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
        f"{share:.2%} of delivered orders missed the promised date.", scope,
    )
    tiles = [
        {"label": "Late share", "value": share, "kind": "percent_precise",
         "comparison": f"vs {1-share:.2%} on time"},
    ]
    delays = load_delays(state).dropna(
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
        f"{scope} Arriving on the promised day is on time.",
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
        f"{scope} Late orders only; calendar days past the promised date.",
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


def placeholder(screen):
    """Keep upcoming team work separate from the completed reliability screen."""
    st.title(screen)
    st.info(
        f"Placeholder — {screen} will be implemented in "
        f"{SCREEN_ISSUES[screen]}. Figures are not available on this screen yet."
    )


screen = st.sidebar.radio("Navigation", SCREENS, key="screen")
state, place = state_filter() if screen in FILTERED_SCREENS else (None, ALL_STATES)
if screen == "Promise Reliability":
    st.sidebar.caption(
        f"{place} · Full historical period: {FULL_PERIOD}. "
        "These are historical orders, not current performance."
    )
    promise_reliability(state, place)
else:
    placeholder(screen)
