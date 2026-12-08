"""The dashboard's screens. Run it with:  streamlit run streamlit_app.py

Screens read the existing database metrics and use the shared chart style.
The remaining analysis screens are completed in their own Issues.

Rule for a public app on a shared login: no box where a viewer can type SQL.
Filters (dropdowns, sliders, dates) pass values to the queries as parameters.
"""

from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard import art, charts, db, metrics

st.set_page_config(page_title="The Delivery Promise · Tucana Marketplace", layout="wide")

ROOT = Path(__file__).resolve().parent
st.html(ROOT / "dashboard" / "style.css")

SCREENS = [
    "Promise Reliability",
    "Customer Impact",
    "State Priorities",
    "Seasonal Planning",
]
SCREEN_ISSUES = {}
FULL_PERIOD = "4 Sep 2023–17 Oct 2025"
ALL_STATES = "All states"
STATE_FILTER = "Customer state"
# Screens that carry the state filter; State Priorities always shows every state.
FILTERED_SCREENS = ["Promise Reliability", "Customer Impact", "Seasonal Planning"]


def begin_briefing():
    """Run before the navigation widget is recreated; retain any chosen state."""
    st.session_state["screen"] = SCREENS[0]


def delivery_route(screen):
    """Deliver each new page in a box, and show its place among the four screens.

    Both play only when the page changes, so opening the app or choosing a
    state does not set them off.
    """
    stop = SCREENS.index(screen) if screen in SCREENS else -1
    last, start = st.session_state.get("route", (-1, -1))
    arrived = stop != last
    if arrived:
        last, start = stop, last
        st.session_state["route"] = (last, start)
    pace = art.OPENING if start < 0 else art.BETWEEN
    # Always drawn, so the page below keeps its place when the box has gone.
    with st.container(key="delivery"):
        if arrived:
            st.html(art.delivery(pace))
    if stop >= 0:
        st.html(art.route(start, stop, pace))


def cover():
    """The original brief is rendered directly, never copied or rewritten."""
    with st.container(key="cover-hero"):
        with st.container(key="hero-scene"):
            st.html(art.cover_scene())
        st.markdown("TUCANA MARKETPLACE · MSBA TEAM")
        st.title("The Delivery Promise", anchor=False)
        st.write(
            "An executive briefing on delivery reliability, customer experience, "
            "and investigation priorities."
        )
        st.button(
            "Begin the briefing →", type="primary", key="begin-briefing",
            on_click=begin_briefing,
        )
    with st.container(key="stakeholder-brief", border=True):
        st.subheader("Stakeholder brief")
        st.markdown((ROOT / "briefs" / "stakeholder-email.md").read_text(encoding="utf-8"))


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
def load_state_rates():
    return metrics.state_late_share(db.get_engine())



@st.cache_data(ttl=600)
def load_state_counts():
    return metrics.state_late_count(db.get_engine())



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
    st.caption("How often do we break our promises?")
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
         "comparison": f"vs {1-share:.1%} on time"},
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
        f"{late:,} of {delivered:,} delivered orders are late.",
        f"{place} · {FULL_PERIOD} · arriving on the promised day is on time.",
    )
    st.write(
        "Orders without an actual delivery date are excluded because "
        "lateness cannot be judged."
    )
    if not has_delays:
        charts.nothing_to_show("late-order delay measures")
        return

    charts.headline(
        f"Median delay is {median_text}; "
        f"the 90th-percentile delay is {p90_text}.",
        f"{place} · {FULL_PERIOD} · late orders only; calendar days past the promised date.",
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


@st.cache_data(ttl=600)
def load_review_score(state=None):
    return metrics.review_score(db.get_engine(), state=state)


@st.cache_data(ttl=600)
def load_one_star(state=None):
    return metrics.one_star_share(db.get_engine(), state=state)


@st.cache_data(ttl=600)
def load_score_by_band(state=None):
    return metrics.score_by_band(db.get_engine(), state=state)


# design.md labels the last lateness band "8+ days late" (same orders as the
# spec's "more than 7 days late").
BAND_LABELS = {"More than 7 days late": "8+ days late"}
# "Late" keeps one color on every chart: the accent, as in Q3 and Q4.
LATE_BANDS = ["1–3 days late", "4–7 days late", "8+ days late"]


def review_scope(place):
    return (
        f"{place} · Full historical period ({FULL_PERIOD}) · "
        "latest review per delivered order."
    )


def customer_impact(state, place):
    st.title("Customer Impact")
    st.caption("Why does it matter?")
    scores = load_review_score(state).set_index("timeliness")
    one_star = load_one_star(state).set_index("timeliness")
    bands = load_score_by_band(state)
    if not {"On time", "Late"} <= set(scores.index) or not {"On time", "Late"} <= set(one_star.index):
        charts.nothing_to_show("reviewed delivered orders")
        return

    on_time_score = float(scores.at["On time", "avg_review_score"])
    late_score = float(scores.at["Late", "avg_review_score"])
    on_time_reviewed = int(scores.at["On time", "reviewed_orders"])
    late_reviewed = int(scores.at["Late", "reviewed_orders"])
    # Metrics return percentages on a 0–100 scale; chart helpers use fractions.
    on_time_one_star = float(one_star.at["On time", "one_star_share_pct"]) / 100
    late_one_star = float(one_star.at["Late", "one_star_share_pct"]) / 100
    on_time_text = charts.fmt(on_time_score, "score")

    charts.headline(
        f"Late orders average {charts.fmt(late_score, 'score')} stars "
        f"versus {on_time_text} on time.",
        f"{on_time_reviewed:,} on-time and {late_reviewed:,} late reviewed orders · "
        + review_scope(place),
    )
    bands = bands.assign(band=bands["band"].replace(BAND_LABELS))
    worst = bands[bands["band"] == "8+ days late"]
    tiles = [
        {"label": "Late review score", "value": late_score, "kind": "score",
         "comparison": f"vs {on_time_text} on time"},
        {"label": "Late 1-star share", "value": late_one_star, "kind": "percent",
         "comparison": f"vs {charts.fmt(on_time_one_star, 'percent')} on time"},
    ]
    if not worst.empty:
        tiles.append(
            {"label": "8+ days score", "value": float(worst.iloc[0]["avg_review_score"]),
             "kind": "score", "comparison": f"vs {on_time_text} on time"}
        )
    charts.kpi_row(tiles)

    timeliness = ["On time", "Late"]
    charts.headline(
        # The gap between the two scores as shown, so the figures add up.
        f"Being late costs {round(on_time_score, 2) - round(late_score, 2):.2f} "
        "stars per review on average.",
        f"Average review score, 0–5 stars · {review_scope(place)}",
    )
    charts.show(charts.ordered_bar(
        pd.DataFrame({"group": timeliness, "score": [on_time_score, late_score]}),
        "group", "score", "score", maximum=5, height=200,
        colors={"Late": charts.ACCENT},
    ))
    charts.headline(
        f"{charts.fmt(late_one_star, 'percent')} of late orders get a 1-star "
        f"review, against {charts.fmt(on_time_one_star, 'percent')} on time.",
        f"{review_scope(place)} Share of reviewed orders whose latest review is 1 star.",
    )
    charts.show(charts.ordered_bar(
        pd.DataFrame({"group": timeliness, "share": [on_time_one_star, late_one_star]}),
        "group", "share", "percent", height=200,
        colors={"Late": charts.ACCENT},
    ))

    if bands.empty:
        charts.nothing_to_show("lateness bands")
        return
    by_band = bands.set_index("band")["avg_review_score"]
    if {"On time", "8+ days late"} <= set(by_band.index):
        q5_takeaway = (
            f"Review scores fall from {charts.fmt(by_band['On time'], 'score')} "
            f"to {charts.fmt(by_band['8+ days late'], 'score')} as lateness grows."
        )
    else:
        q5_takeaway = "Review scores by how late the order arrived."
    charts.headline(
        q5_takeaway,
        f"Average review score by days past the promised date, 0–5 stars · {review_scope(place)}",
    )
    charts.show(charts.ordered_bar(
        bands, "band", "avg_review_score", "score", maximum=5, height=400,
        colors={band: charts.ACCENT for band in LATE_BANDS},
    ))


def state_priorities():
    st.title("State Priorities")
    st.caption("Where are the problems concentrated?")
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
        f"Historical database results · {FULL_PERIOD} · "
        "Delivered orders with an actual delivery date; customer state.",
    )
    charts.kpi_row([
        {"label": f"Highest late rate · {rate_lead['state_name']}",
         "value": rate_lead["late_share"], "kind": "percent",
         "comparison": f"vs {overall:.1%} overall (all delivered orders)"},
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
                    f"{rate_lead['state_name']} leads at {rate_lead['late_share']:.1%} late.",
                    f"{FULL_PERIOD}; at least 300 delivered orders per state; top five late rates.",
                )
            else:
                charts.headline(
                    f"{count_lead['state_name']} has {count_lead['late_orders']:,} late deliveries.",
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
                maximum=max(0.30, float(rate["late_share"].max()) * 1.3, overall * 1.3)
                if question == "Q6" else None,
                reference=(overall, f"Overall {overall:.1%}") if question == "Q6" else None,
            ))
    shared_names = ", ".join(metrics.STATE_NAMES[state] for state in sorted(shared))
    st.markdown("Shared states: " + (shared_names or "None — the two top-five lists do not overlap."))
    st.caption(
        "These rankings identify investigation priorities. They do not establish the cause "
        "of delays or prove that additional capacity is the solution."
    )


@st.cache_data(ttl=600)
def load_monthly(state=None):
    return metrics.monthly_late_share(db.get_engine(), state=state)


@st.cache_data(ttl=600)
def load_volume(state=None):
    return metrics.volume_change(db.get_engine(), state=state)


@st.cache_data(ttl=600)
def load_days(state=None):
    return metrics.promised_vs_actual_days(db.get_engine(), state=state)


def _days_text(value):
    return f"{value:.0f}" if float(value).is_integer() else f"{value:.1f}"


SURGE = 0.25  # AC-15: a volume change of +25% or more is an order surge


def _listed(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" and {items[-1]}"


def volume_takeaway(months, by_month):
    """AC-15: say which of the worst months came with an order surge."""
    def named(month):
        return f"{month:%B %Y} ({charts.fmt(by_month[month], 'change')})"

    valued = [m for m in months if pd.notna(by_month.get(m))]
    surge = [named(m) for m in valued if by_month[m] >= SURGE]
    calm = [named(m) for m in valued if by_month[m] < SURGE]
    if surge and calm:
        text = (f"{_listed(surge)} came with an order surge, while "
                f"{_listed(calm)} ran late without one.")
    elif surge:
        text = f"{_listed(surge)} {'all ' if len(surge) > 1 else ''}came with an order surge."
    elif calm:
        text = f"{_listed(calm)} ran late without an order surge."
    else:
        return "The worst months have no volume comparison."
    missing = [f"{m:%B %Y}" for m in months if m not in valued]
    if missing:
        text += f" {_listed(missing)}: no volume comparison."
    return text


MONTHLY_PERIOD = "Jan 2024–Aug 2025"
MONTHLY_SCOPE = (
    f"{MONTHLY_PERIOD} · 20 full order months · delivered orders, by the month "
    "the order was placed."
)


def seasonal_planning(state=None, place="All states"):
    """Screen 4. `state` (a state code) and `place` (its name) come from the
    sidebar's state filter; the default is all states."""
    st.title("Seasonal Planning")
    st.caption("When do the problems intensify?")
    monthly = load_monthly(state)
    # The normal month is the median of the months with enough orders (spec
    # Q8, AC-14), taken from the rows already loaded: one query per visit.
    normal_pct = (
        monthly.loc[~monthly["thin"], "late_share_pct"].median()
        if not monthly.empty else float("nan")
    )
    # 2: say how many of the 20 months have enough orders to chart.
    charted = int((~monthly["thin"]).sum()) if not monthly.empty else 0
    months_text = (
        "20 full order months" if charted == 20
        else f"{charted} of 20 order months with enough orders"
    )
    st.sidebar.caption(
        f"{place} · {MONTHLY_PERIOD}: {months_text}. "
        "These are historical orders, not current performance."
    )
    if monthly.empty or pd.isna(normal_pct):
        # AC-14: a short note in place of the charts, as the screen's headline.
        charts.headline(
            f"{place} has too few orders for a monthly view.",
            f"No month in {MONTHLY_PERIOD} has 30 or more delivered orders, "
            "so a monthly late share would swing on one or two orders.",
        )
        return

    # Metrics return percentages on a 0–100 scale; chart helpers use fractions.
    normal = float(normal_pct) / 100
    normal_text = charts.fmt(normal, "percent_precise")
    data = monthly.assign(
        month=pd.to_datetime(monthly["month"]),
        share=monthly["late_share_pct"] / 100,
    )
    worst = data[data["highlighted"]].sort_values(
        ["share", "month"], ascending=[False, True]
    )
    peak = worst.iloc[0]
    charts.headline(
        f"{peak['month']:%B %Y} peaked at {charts.fmt(peak['share'], 'percent')} late, "
        f"versus {normal_text} normal.",
        f"{place} · {MONTHLY_SCOPE}",
    )
    charts.kpi_row([
        {"label": f"{row.month:%B %Y}", "value": row.share, "kind": "percent",
         "comparison": f"vs {normal_text} normal"}
        for row in worst.itertuples()
    ])
    st.caption("January–May 2024: launch ramp-up.")

    names = [f"{month:%B %Y}" for month in worst["month"]]
    listed = ", ".join(names[:-1]) + f" and {names[-1]}" if len(names) > 1 else names[0]
    charts.headline(
        f"{listed} ran furthest above the {normal_text} normal month.",
        f"{place} · {MONTHLY_PERIOD} · share of delivered orders that arrived "
        "after the promised date, per order month; the dashed line is the "
        "normal (median) month.",
    )
    # AC-14: a thin month (one state chosen) has no value and is marked in grey.
    thin = data[data["thin"]]
    charts.show(charts.monthly_lines(
        data,
        [{"column": "share", "label": "Monthly late share", "color": charts.ACCENT}],
        "percent",
        reference=(normal, f"Normal month {normal_text}"),
        focus_months=[f"{month:%Y-%m-%d}" for month in worst["month"]],
        height=420,
        too_few_orders=thin["month"].tolist(),
    ))
    if not thin.empty:
        st.caption(
            "Too few orders (fewer than 30 delivered): "
            + ", ".join(f"{month:%b %Y}" for month in thin["month"]) + "."
        )

    focus = [f"{month:%Y-%m-%d}" for month in worst["month"].sort_values()]
    chronological = worst.sort_values("month")["month"].tolist()

    # Q9 (AC-1, AC-10): order volume against the previous 3 months.
    volume = load_volume(state).assign(
        month=lambda f: pd.to_datetime(f["month"]),
        change=lambda f: f["volume_change_pct"] / 100,
    )
    by_month = volume.set_index("month")["change"]
    charts.headline(
        volume_takeaway(chronological, by_month),
        f"{place} · {MONTHLY_PERIOD} · orders placed in each month against "
        "the average of the 3 months before "
        "it, so the first comparison is April 2024. A surge is +25% or more.",
    )
    charts.show(charts.monthly_lines(
        volume,
        [{"column": "change", "label": "Volume change vs previous 3 months",
          "color": charts.ACCENT}],
        "change", focus_months=focus, height=330, insufficient_history=True,
        too_few_orders=volume.loc[volume["note"] == "too few orders", "month"].tolist(),
    ))

    # Q10 (AC-11): median promised and actual delivery days.
    days = load_days(state).assign(month=lambda f: pd.to_datetime(f["month"]))
    by_days = days.set_index("month")
    # October 2024 is the normal month before the peak: the month before the
    # earliest highlighted month, kept only if it has medians.
    reference = chronological[0] - pd.offsets.MonthBegin(1)
    shown = ([reference] if reference in by_days.index
             and pd.notna(by_days.at[reference, "median_actual_days"]) else []) + chronological
    shown = [m for m in shown if pd.notna(by_days.at[m, "median_actual_days"])]
    peaks = [m for m in chronological if m in shown]
    if peaks:
        actual = by_days.loc[peaks, "median_actual_days"]
        promised = by_days.loc[peaks, "median_promised_days"]
        span = lambda values: (
            _days_text(values.min()) if values.min() == values.max()
            else f"{_days_text(values.min())}–{_days_text(values.max())}"
        )
        # AC-16: say the promise held while delivery slowed (or did not).
        verb, tail = "took", ""
        if reference in shown:
            before = by_days.at[reference, "median_actual_days"]
            slowed = actual.max() > before
            verb = "slowed to" if slowed else "took"
            tail = (f", {'from' if slowed else 'against'} {_days_text(before)} days "
                    f"in {reference:%B %Y}")
        charts.headline(
            f"Checkout kept promising {span(promised)} days while delivery {verb} "
            f"{span(actual)} days in the highlighted months{tail}.",
            f"{place} · {MONTHLY_PERIOD} · median days from order to delivery, "
            "and median days promised at order, per order month. Two separate "
            "medians, not days late.",
        )
    charts.show(charts.monthly_lines(
        days,
        [{"column": "median_promised_days", "label": "Median promised days",
          "color": charts.NEUTRAL, "dash": "dash"},
         {"column": "median_actual_days", "label": "Median actual days",
          "color": charts.ACCENT}],
        "days", focus_months=focus, height=330,
        too_few_orders=days.loc[days["thin"], "month"].tolist(),
    ))
    if shown:
        st.caption(" ".join(
            f"{m:%B %Y}: {_days_text(by_days.at[m, 'median_promised_days'])} promised / "
            f"{_days_text(by_days.at[m, 'median_actual_days'])} actual."
            for m in shown
        ))


def placeholder(screen):
    """Keep upcoming team work separate from the completed reliability screen."""
    st.title(screen)
    st.info(
        f"Placeholder — {screen} will be implemented in "
        f"{SCREEN_ISSUES[screen]}. Figures are not available on this screen yet."
    )


with st.sidebar.container(key="sidebar-brand"):
    st.markdown("**Tucana Marketplace**")
    st.caption("The Delivery Promise")
screen = st.sidebar.radio("Navigation", ["Cover", *SCREENS], key="screen")
# Before any query, so the delivery plays while the numbers load.
delivery_route(screen)
state, place = state_filter() if screen in FILTERED_SCREENS else (None, ALL_STATES)
if screen == "Cover":
    cover()
elif screen == "Promise Reliability":
    st.sidebar.caption(
        f"{place} · Full historical period: {FULL_PERIOD}. "
        "These are historical orders, not current performance."
    )
    promise_reliability(state, place)
elif screen == "Customer Impact":
    st.sidebar.caption(
        f"{place} · Full historical period: {FULL_PERIOD}. "
        "Latest review per delivered order."
    )
    customer_impact(state, place)
elif screen == "State Priorities":
    st.sidebar.caption(f"All states ranked · Full historical period: {FULL_PERIOD}.")
    state_priorities()
elif screen == "Seasonal Planning":
    seasonal_planning(state, place)
else:
    placeholder(screen)
