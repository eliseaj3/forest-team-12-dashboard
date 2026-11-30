"""Offline design prototype. Run: conda run -n dashboard python -m streamlit run mockup.py.

Fixed historical reference fixtures support design review and the finalized
specification's acceptance cases. No database code is imported or executed.
"""

import json
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
SCREENS = ["Cover", "Promise Reliability", "Customer Impact", "State Priorities", "Seasonal Planning"]
FULL_PERIOD = "4 Sep 2023–17 Oct 2025"
MONTHLY_PERIOD = "Jan 2024–Aug 2025 · 20 complete order months"
STATES = {
    "AC": "Acre", "AP": "Amapá", "AM": "Amazonas", "DF": "Distrito Federal",
    "ES": "Espírito Santo", "GO": "Goiás", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "PA": "Pará", "PB": "Paraíba",
    "PR": "Paraná", "PE": "Pernambuco", "RN": "Rio Grande do Norte",
    "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "TO": "Tocantins",
    "AL": "Alagoas", "MA": "Maranhão", "SE": "Sergipe", "PI": "Piauí",
    "CE": "Ceará", "SP": "São Paulo", "RJ": "Rio de Janeiro",
    "MG": "Minas Gerais", "BA": "Bahia", "RS": "Rio Grande do Sul",
}


def reference_data():
    """Read a bundled aggregate snapshot, never a live connection."""
    return json.loads((ROOT / "mockup_reference.json").read_text())


def go_to_first_analysis():
    st.session_state["screen"] = "Promise Reliability"


def state_name(code):
    return "All states" if code == "ALL" else STATES[code]


def fixed_source(snapshot, period=FULL_PERIOD, code="ALL"):
    date = snapshot["verified_at_utc"][:10]
    return (f"Fixed historical reference snapshot · checked {date} · {period} · "
            f"{state_name(code)} · not current November 2026 performance.")


def save_customer_state():
    st.session_state["selected_state"] = st.session_state["_customer_state"]


def customer_state_filter(snapshot):
    options = ["All states", *sorted(state_name(code) for code in snapshot["eligible_states"])]
    st.session_state.setdefault("selected_state", "All states")
    st.session_state["_customer_state"] = st.session_state["selected_state"]
    selected = st.sidebar.selectbox(
        "Customer state", options, key="_customer_state", on_change=save_customer_state,
        help="All states, or one of the 21 states with at least 300 delivered orders. Updates every figure on this screen.",
    )
    return "ALL" if selected == "All states" else next(code for code in snapshot["eligible_states"] if state_name(code) == selected)


def growth_text(value):
    return "not enough history" if value is None or value != value else f"{value:+.0%}".replace("-", "−")


def cover(snapshot):
    st.title(snapshot["display_name"])
    st.markdown((ROOT / "briefs" / "stakeholder-email.md").read_text())
    st.button("Open Promise Reliability", type="primary", on_click=go_to_first_analysis)


def customer_impact(snapshot, code):
    import pandas as pd
    from dashboard import charts

    values = snapshot["by_state"][code]["overview"]
    on_time, late = values["on_time_score"], values["late_score"]
    note = (f"{fixed_source(snapshot, code=code)} Delivered orders with a review; latest review per order. "
            f"{values['on_time_reviews']:,} on-time and {values['late_reviews']:,} late reviews.")
    st.title("Customer Impact")
    charts.headline(
        f"Late orders average {late:.2f} stars versus {on_time:.2f} on time.", note,
    )
    charts.kpi_row([
        {"label": "Late-order review score", "value": late, "kind": "score",
         "comparison": f"vs {on_time:.2f} stars on time"},
        {"label": "Late-order 1-star share", "value": values["late_one_star"], "kind": "percent",
         "comparison": f"vs {values['on_time_one_star']:.1%} on time"},
        {"label": "Review score: 8+ days late", "value": values["score_8_plus"], "kind": "score",
         "comparison": f"vs {on_time:.2f} stars on time"},
    ])
    charts.headline(f"Q3 · Reviews average {on_time:.2f} stars on time versus {late:.2f} late.", note)
    data = pd.DataFrame({"group": ["On time", "Late"], "score": [on_time, late]})
    charts.show(charts.ordered_bar(data, "group", "score", "score", maximum=5,
                                   colors={"On time": charts.NEUTRAL, "Late": charts.NEGATIVE}, height=210))
    charts.headline(f"Q4 · {values['late_one_star']:.1%} of late orders receive 1 star.", note)
    data = pd.DataFrame({"group": ["On time", "Late"], "share": [values["on_time_one_star"], values["late_one_star"]]})
    charts.show(charts.ordered_bar(data, "group", "share", "percent", maximum=1,
                                   colors={"On time": charts.NEUTRAL, "Late": charts.NEGATIVE}, height=210))
    charts.headline(f"Q5 · Review scores change from {on_time:.2f} to {values['score_8_plus']:.2f} as lateness grows.", note)
    data = pd.DataFrame({"band": ["On time", "1–3 days late", "4–7 days late", "8+ days late"],
                         "score": [on_time, values["score_1_3"], values["score_4_7"], values["score_8_plus"]]})
    charts.show(charts.ordered_bar(data, "band", "score", "score", maximum=5, height=420,
                                   colors={"On time": charts.NEUTRAL, "8+ days late": charts.NEGATIVE}))
    st.caption("These comparisons describe an association with reviews; they do not prove the effect of additional spending.")


def promise_reliability(snapshot, code):
    import pandas as pd
    from dashboard import charts

    st.title("Promise Reliability")
    values = snapshot["by_state"][code]["overview"]
    late, delivered = values["late"], values["delivered"]
    median, p90 = values["median_days"], values["p90_days"]
    share = late / delivered
    charts.headline(
        f"{share:.2%} of delivered orders missed the promised date.",
        f"{fixed_source(snapshot, code=code)} Q1–Q2; delivered orders with a delivery date.",
    )
    charts.kpi_row([
        {"label": "Late-delivery share", "value": share, "kind": "percent_precise",
         "comparison": f"vs {1-share:.2%} on time"},
        {"label": "Median delay", "value": median, "kind": "days",
         "comparison": f"vs {p90:g}-day 90th percentile · late orders only"},
        {"label": "90th-percentile delay", "value": p90, "kind": "days",
         "comparison": f"vs {median:g}-day median · late orders only"},
    ])
    charts.headline(
        f"Q1 · {late:,} of {delivered:,} delivered orders are late.",
        f"{fixed_source(snapshot, code=code)} Arriving on the promised day is on time.",
    )
    st.write("Delivered orders without an actual delivery date are excluded because lateness cannot be judged.")
    charts.headline(
        f"Q2 · Median delay is {median:g} days; the 90th-percentile delay is {p90:g} days.",
        f"{fixed_source(snapshot, code=code)} Late delivered orders only; days past the promised date.",
    )
    data = pd.DataFrame({"measure": ["Median delay", "90th-percentile delay"], "days": [median, p90]})
    charts.show(charts.ordered_bar(data, "measure", "days", "days", height=230,
                                   colors={"90th-percentile delay": charts.ACCENT}))
    st.markdown(f"**Median — {median:g} days:** the middle of the late-order delay distribution.")
    st.markdown(f"**90th percentile — {p90:g} days:** about 90% of late orders are no more than {p90:g} days late; about 10% are later.")
    st.caption("The chart measures days past the promise. It does not set a service target.")


def state_priorities(snapshot):
    import pandas as pd
    from dashboard import charts

    st.title("State Priorities")
    states = pd.DataFrame(snapshot["states"])
    rate = states[states.delivered >= 300].sort_values(["late_share", "state"], ascending=[False, True]).head(5)
    count = states.sort_values(["late", "state"], ascending=[False, True]).head(5)
    shared = set(rate.state) & set(count.state)
    rate_lead, count_lead = rate.iloc[0], count.iloc[0]
    overall = snapshot["late"] / snapshot["delivered"]
    charts.headline(
        ("The two top-five rankings share no state: smaller states lead on late rate; larger states hold most late orders."
         if not shared else f"{len(shared)} states appear in both top-five rankings; investigate reliability and scale together."),
        f"Q6–Q7 · {fixed_source(snapshot)} Delivered orders; customer state.",
    )
    charts.kpi_row([
        {"label": f"Highest late rate · {state_name(rate_lead.state)}", "value": rate_lead.late_share, "kind": "percent",
         "comparison": f"vs {overall:.1%} overall · states with ≥300 delivered orders"},
        {"label": f"Most late deliveries · {state_name(count_lead.state)}", "value": count_lead.late, "kind": "count",
         "comparison": f"of {snapshot['late']:,} late deliveries overall ({count_lead.late / snapshot['late']:.1%})"},
        {"label": "States shared by both lists", "value": len(shared), "kind": "count",
         "comparison": "out of 5 possible shared states · verified historical lists"},
    ])
    left, right = st.columns(2, gap="large")
    for column, data, question, value, kind in [
        (left, rate.copy(), "Q6", "late_share", "percent"),
        (right, count.copy(), "Q7", "late", "count"),
    ]:
        with column:
            if question == "Q6":
                charts.headline(f"Q6 · {state_name(rate_lead.state)} leads at {rate_lead.late_share:.1%} late.",
                                f"{FULL_PERIOD}; ≥300 delivered orders per state; top five late rates.")
            else:
                charts.headline(f"Q7 · {state_name(count_lead.state)} has {count_lead.late:,} late deliveries.",
                                f"{FULL_PERIOD}; all states eligible; top five late counts.")
            data["label"] = data.apply(
                lambda row: f"{state_name(row.state)}<br>"
                + (f"{row.delivered:,} delivered" if question == "Q6" else f"{row.late / snapshot['late']:.1%} of all late")
                + ("<br>In both top fives" if row.state in shared else ""), axis=1,
            )
            focus_states = shared | {rate_lead.state, count_lead.state}
            colors = {row.label: charts.ACCENT if row.state in focus_states else charts.NEUTRAL
                      for row in data.itertuples()}
            charts.show(charts.ordered_bar(
                data, "label", value, kind, colors=colors, height=400,
                reference=(overall, f"Overall {overall:.1%}") if question == "Q6" else None,
            ))
    st.info("Shared states: " + (", ".join(state_name(s) for s in sorted(shared)) if shared else "None — the two top-five lists do not overlap."))
    st.caption("These rankings identify investigation priorities. They do not establish the cause of delays or prove that additional capacity is the solution.")


def seasonal_planning(snapshot, code):
    import pandas as pd
    from dashboard import charts

    st.title("Seasonal Planning")
    monthly = pd.DataFrame(snapshot["by_state"][code]["months"])
    monthly["month"] = pd.to_datetime(monthly["month"])
    worst = monthly.dropna(subset=["late_share"]).sort_values(["late_share", "month"], ascending=[False, True]).head(3)
    focus_months = worst.month.dt.strftime("%Y-%m-%d").tolist()
    normal = float(monthly.late_share.median())
    leader = worst.iloc[0]
    note = fixed_source(snapshot, MONTHLY_PERIOD, code)
    charts.headline(
        f"{leader.month:%B %Y} peaked at {leader.late_share:.1%} late, versus {normal:.2%} in a normal month.",
        f"Q8–Q10 · {note}",
    )
    charts.kpi_row([
        {"label": f"{row.month:%B %Y} late rate", "value": row.late_share, "kind": "percent",
         "comparison": f"vs {normal:.2%} normal · {(row.late_share-normal)*100:+.1f} percentage points"}
        for row in worst.itertuples()
    ])
    st.info("January–May 2024: launch ramp-up. January, February and March 2024: not enough history for a volume comparison. Comparisons begin April 2024. Normal is a historical median, not a target.")
    charts.headline(
        f"Q8 · The three worst months stand above a {normal:.2%} normal-month late rate.",
        f"{note} Delivered orders by order month; exactly 20 monthly points. "
        "Normal is the median monthly late share for the selected customer state.",
    )
    charts.show(charts.monthly_lines(monthly, [
        {"column": "late_share", "label": "Late share", "color": charts.NEGATIVE},
    ], "percent", reference=(normal, f"Normal month · {normal:.2%}"), focus_months=focus_months, height=490))
    st.caption("Highlighted months: " + "; ".join(f"{row.month:%B %Y}: {row.late_share:.1%}" for row in worst.itertuples()))
    charts.headline(
        "Q9 · Volume changes differ: " + "; ".join(f"{row.month:%B %Y} {growth_text(row.volume_change)}" for row in worst.itertuples()) + ".",
        f"{note} All orders, any status, for the selected customer state; each month versus its own previous 3 months' average. "
        "Plots April 2024 onward only; January–March have no comparison value. Headline growth rounds to whole percentages; hover values retain one decimal.",
    )
    charts.show(charts.monthly_lines(monthly, [
        {"column": "volume_change", "label": "Volume change vs previous 3 months", "color": charts.ACCENT},
    ], "percent", focus_months=focus_months, insufficient_history=True))
    april = monthly[monthly.month == "2024-04-01"].iloc[0]
    st.caption(f"April 2024: {growth_text(april.volume_change)}. January–March 2024: not enough history. "
               "January–May 2024 is launch ramp-up, not evidence of a recurring seasonal surge.")
    october = monthly[monthly.month == "2024-10-01"].iloc[0]
    actual_low, actual_high = worst.actual_days.min(), worst.actual_days.max()
    promise_low = min(october.promised_days, worst.promised_days.min())
    promise_high = max(october.promised_days, worst.promised_days.max())
    if code == "ALL":
        takeaway = (f"Delivery slowed to {actual_low:g}–{actual_high:g} days from {october.actual_days:g}, "
                    f"while promised windows stayed broadly at {promise_low:g}–{promise_high:g} days.")
    else:
        takeaway = (f"Actual delivery took {actual_low:g}–{actual_high:g} days in the highlighted months versus "
                    f"{october.actual_days:g} in October; promised windows ranged {promise_low:g}–{promise_high:g} days.")
    charts.headline(
        f"Q10 · {takeaway}",
        f"{note} Delivered orders; medians of days from order placement. "
        "Separate medians of days from order to promise and order to delivery; not median days late.",
    )
    charts.show(charts.monthly_lines(monthly, [
        {"column": "promised_days", "label": "Promised days", "color": charts.NEUTRAL, "dash": "dash"},
        {"column": "actual_days", "label": "Actual days", "color": charts.ACCENT},
    ], "days", focus_months=focus_months))
    context = monthly[monthly.month.isin([pd.Timestamp("2024-10-01"), *worst.month.tolist()])]
    st.caption("; ".join(f"{row.month:%B %Y}: {row.promised_days:g} promised vs {row.actual_days:g} actual days" for row in context.itertuples()) + ".")
    st.caption("Slower delivery does not mean the typical order exceeded its promise. A median below the promised median can coexist with a substantial late share; these comparisons do not establish why orders were late.")


st.set_page_config(page_title="Tucana · Design mockup", layout="wide")
st.warning("Mockup: made-up numbers")
screen = st.sidebar.radio("Screens", SCREENS, key="screen")
snapshot = reference_data()
code = customer_state_filter(snapshot) if screen in ("Promise Reliability", "Customer Impact", "Seasonal Planning") else "ALL"
if screen != "Cover":
    st.sidebar.markdown("**Reporting scope**")
    st.sidebar.caption(MONTHLY_PERIOD if screen == "Seasonal Planning" else f"Q1–Q7 · {FULL_PERIOD}")
    st.sidebar.caption("Historical evidence only — not current November 2026 performance.")
    st.sidebar.caption("Fixed historical reference fixtures for design review; the mockup never connects to a database.")
    if screen == "State Priorities":
        st.sidebar.caption("All states ranked; no customer-state filter on this screen.")
if screen == "Cover":
    cover(snapshot)
elif screen == "Customer Impact":
    customer_impact(snapshot, code)
elif screen == "Promise Reliability":
    promise_reliability(snapshot, code)
elif screen == "State Priorities":
    state_priorities(snapshot)
else:
    seasonal_planning(snapshot, code)
