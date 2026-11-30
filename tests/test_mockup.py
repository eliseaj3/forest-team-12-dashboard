"""Review-critical prototype behavior, without a database connection."""

import json
from pathlib import Path

import pandas as pd
import pytest
import sqlalchemy
import streamlit as st
from streamlit.testing.v1 import AppTest

from dashboard import charts

ROOT = Path(__file__).resolve().parents[1]
ELIGIBLE_NAMES = {
    "AL": "Alagoas", "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal",
    "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MG": "Minas Gerais",
    "MS": "Mato Grosso do Sul", "MT": "Mato Grosso", "PA": "Pará", "PB": "Paraíba",
    "PE": "Pernambuco", "PI": "Piauí", "PR": "Paraná", "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul", "SC": "Santa Catarina",
    "SE": "Sergipe", "SP": "São Paulo",
}


def test_all_five_screens_are_offline_and_keep_the_approved_structure(monkeypatch):
    def connection_forbidden(*args, **kwargs):
        raise AssertionError("The mockup must not open a database connection")

    monkeypatch.setattr(sqlalchemy, "create_engine", connection_forbidden)
    monkeypatch.setattr(st, "connection", connection_forbidden)
    app = AppTest.from_file(str(ROOT / "mockup.py"), default_timeout=30).run()
    expected = [
        ("Cover", 0, 0, []),
        ("Promise Reliability", 3, 1, ["Q1", "Q2"]),
        ("Customer Impact", 3, 3, ["Q3", "Q4", "Q5"]),
        ("State Priorities", 3, 2, ["Q6", "Q7"]),
        ("Seasonal Planning", 3, 3, ["Q8", "Q9", "Q10"]),
    ]
    assert app.radio[0].options == [row[0] for row in expected]  # AC-12; cover is the approved exception.
    for screen, tiles, plots, questions in expected:
        app.radio[0].set_value(screen).run()
        assert not app.exception, f"{screen}: {app.exception}"
        assert app.main[0].type == "warning"
        assert app.warning[0].value == "Mockup: made-up numbers"
        assert len(app.metric) == tiles
        assert len(app.get("plotly_chart")) == plots
        assert len(app.selectbox) == (1 if screen in ("Promise Reliability", "Customer Impact", "Seasonal Planning") else 0)
        if app.selectbox:
            assert app.selectbox[0].value == "All states"
        assert not app.date_input and not app.multiselect and not app.slider
        assert not app.text_input and not app.number_input and not app.checkbox
        headings = [element.value for element in app.subheader]
        assert [h.split(" · ")[0] for h in headings[1:]] == questions
        if screen == "Cover":
            assert app.markdown[0].value == (ROOT / "briefs/stakeholder-email.md").read_text().strip()
        else:
            sidebar = " ".join(c.value for c in app.sidebar.caption)
            assert "not current November 2026" in sidebar
            assert ("Jan 2024–Aug 2025" if screen == "Seasonal Planning" else "4 Sep 2023–17 Oct 2025") in sidebar


def test_cover_opens_promise_reliability_then_customer_chart_keeps_order():
    app = AppTest.from_file(str(ROOT / "mockup.py"), default_timeout=30).run()
    app.button[0].click().run()
    assert not app.exception
    assert app.radio[0].value == "Promise Reliability"
    app.radio[0].set_value("Customer Impact").run()
    assert len(app.metric) == 3
    plots = [json.loads(chart.proto.spec) for chart in app.get("plotly_chart")]
    assert plots[2]["data"][0]["y"] == ["On time", "1–3 days late", "4–7 days late", "8+ days late"]
    assert plots[2]["layout"]["height"] > plots[0]["layout"]["height"]
    assert plots[2]["layout"]["xaxis"]["range"] == [0, 5]


def test_historical_snapshot_volume_comparisons_start_in_april():
    snapshot = json.loads((ROOT / "mockup_reference.json").read_text())
    for reference in snapshot["by_state"].values():
        months = reference["months"]
        assert len(months) == 20
        assert [m["month"] for m in months[:4]] == ["2024-01-01", "2024-02-01", "2024-03-01", "2024-04-01"]
        assert all(m["previous_three_average"] is None and m["volume_change"] is None for m in months[:3])
        for i in range(3, len(months)):
            average = sum(m["orders"] for m in months[i-3:i]) / 3
            assert months[i]["previous_three_average"] == pytest.approx(average)
            assert months[i]["volume_change"] == pytest.approx(months[i]["orders"] / average - 1)


def test_monthly_charts_align_timeline_and_annotate_launch_period():
    frame = pd.DataFrame(json.loads((ROOT / "mockup_reference.json").read_text())["months"])
    frame["month"] = pd.to_datetime(frame["month"])
    figures = [charts.monthly_lines(frame, [
        {"column": column, "label": column, "color": charts.ACCENT},
    ], kind, focus_months=["2025-03-01", "2025-02-01", "2024-11-01"]) for column, kind in [("late_share", "percent"), ("volume_change", "percent"), ("actual_days", "count")]]
    for figure in figures:
        assert tuple(figure.layout.xaxis.range) == ("2023-12-20", "2025-08-15")
        assert figure.layout.margin.l == 70
        assert figure.layout.margin.r == 45
        ramp = figure.layout.shapes[0]
        assert (ramp.x0, ramp.x1) == ("2024-01-01", "2024-06-01")
        assert any("Launch ramp-up" in a.text for a in figure.layout.annotations)
        assert [s.x0 for s in figure.layout.shapes[1:]] == ["2024-11-01", "2025-02-01", "2025-03-01"]


def plot_specs(app):
    return [json.loads(chart.proto.spec) for chart in app.get("plotly_chart")]


def new_app(screen):
    app = AppTest.from_file(str(ROOT / "mockup.py"), default_timeout=30).run()
    return app.radio[0].set_value(screen).run()


def test_ac_2_and_3_all_state_reliability_values_and_explanations():
    app = new_app("Promise Reliability")
    assert [m.value for m in app.metric] == ["6.77%", "7 days", "22 days"]
    assert any("6,534 of 96,470" in h.value for h in app.subheader)
    chart = plot_specs(app)[0]
    assert chart["data"][0]["x"] == [7, 22]
    assert any("about 90%" in m.value for m in app.markdown)
    assert any("does not set a service target" in c.value for c in app.caption)


def test_ac_4_to_6_customer_review_values_and_populations():
    app = new_app("Customer Impact")
    plots = plot_specs(app)
    assert [f"{v:.2f}" for v in plots[0]["data"][0]["x"]] == ["4.29", "2.27"]
    assert [f"{v:.1%}" for v in plots[1]["data"][0]["x"]] == ["6.6%", "53.8%"]
    assert [f"{v:.2f}" for v in plots[2]["data"][0]["x"]] == ["4.29", "3.29", "2.11", "1.70"]
    assert any("89,443 on-time and 6,381 late reviews" in c.value for c in app.caption)


def test_ac_7_and_8_state_rankings_full_names_and_no_overlap():
    app = new_app("State Priorities")
    plots = plot_specs(app)
    assert [label.split("<br>")[0] for label in plots[0]["data"][0]["y"]] == ["Alagoas", "Maranhão", "Sergipe", "Piauí", "Ceará"]
    assert [f"{v:.1%}" for v in plots[0]["data"][0]["x"]] == ["21.4%", "17.4%", "15.2%", "13.9%", "13.8%"]
    assert [label.split("<br>")[0] for label in plots[1]["data"][0]["y"]] == ["São Paulo", "Rio de Janeiro", "Minas Gerais", "Bahia", "Rio Grande do Sul"]
    assert plots[1]["data"][0]["x"] == [1820, 1495, 519, 396, 325]
    assert "share no state" in app.subheader[0].value
    assert not app.selectbox
    assert app.metric[2].value == "0"


def test_ac_1_and_9_to_11_seasonal_values_primary_chart_and_delivery_context():
    app = new_app("Seasonal Planning")
    late, volume, days = plot_specs(app)
    assert late["layout"]["height"] > max(volume["layout"]["height"], days["layout"]["height"])
    assert len(late["data"][0]["x"]) == 20
    assert [s["x0"] for s in late["layout"]["shapes"][1:]] == ["2024-11-01", "2025-02-01", "2025-03-01"]
    assert late["data"][1]["name"] == "Normal month · 4.44%"
    assert round(late["data"][1]["y"][0] * 100, 2) == 4.44
    rates = dict(zip([s[:10] for s in late["data"][0]["x"]], late["data"][0]["y"]))
    assert [f"{rates[m]:.1%}" for m in ["2025-03-01", "2025-02-01", "2024-11-01"]] == ["19.0%", "14.1%", "12.4%"]
    changes = volume["data"][0]["y"]
    assert changes[:3] == [None, None, None]
    assert [f"{changes[i]:+.0%}" for i in [3, 10, 13, 14]] == ["+37%", "+71%", "-1%", "+10%"]
    assert any("not enough history" in a["text"] for a in volume["layout"]["annotations"])
    for plot in (late, volume, days):
        assert any("Launch ramp-up" in a["text"] for a in plot["layout"]["annotations"])
    assert [days["data"][0]["y"][i] for i in [9, 10, 13, 14]] == [23, 23, 25, 22]
    assert [days["data"][1]["y"][i] for i in [9, 10, 13, 14]] == [10, 13, 14, 13]
    assert "Delivery slowed" in app.subheader[-1].value
    assert "promised windows stayed broadly at 22–25 days" in app.subheader[-1].value


def test_ac_13_eligible_options_sao_paulo_values_and_selection_persistence():
    snapshot = json.loads((ROOT / "mockup_reference.json").read_text())
    eligible = {row["state"] for row in snapshot["states"] if row["delivered"] >= 300}
    assert len(eligible) == 21 and set(snapshot["eligible_states"]) == eligible
    assert eligible == set(ELIGIBLE_NAMES)
    app = new_app("Promise Reliability")
    assert app.selectbox[0].options[0] == "All states"
    assert app.selectbox[0].options == ["All states", *sorted(ELIGIBLE_NAMES.values())]
    app.selectbox[0].set_value("São Paulo").run()
    assert not app.exception
    assert [m.value for m in app.metric] == ["4.49%", "5 days", "17 days"]
    assert any("1,820 of 40,494" in h.value for h in app.subheader)
    app.radio[0].set_value("Customer Impact").run()
    assert app.selectbox[0].value == "São Paulo"
    assert [f"{v:.2f}" for v in plot_specs(app)[0]["data"][0]["x"]] == ["4.32", "2.55"]
    app.radio[0].set_value("State Priorities").run()
    assert not app.selectbox and app.metric[0].label.endswith("Alagoas")
    app.radio[0].set_value("Seasonal Planning").run()
    assert app.selectbox[0].value == "São Paulo"
    assert len(plot_specs(app)[0]["data"][0]["x"]) == 20
    assert plot_specs(app)[0]["data"][1]["name"] == "Normal month · 3.26%"
    app.selectbox[0].set_value("All states").run()
    assert plot_specs(app)[0]["data"][1]["name"] == "Normal month · 4.44%"


def test_every_eligible_state_recomputes_reviews_delays_normal_highlights_and_volume():
    snapshot = json.loads((ROOT / "mockup_reference.json").read_text())
    app = new_app("Promise Reliability")
    names = app.selectbox[0].options[1:]
    for name in names:
        app.radio[0].set_value("Promise Reliability").run()
        app.selectbox[0].set_value(name).run()
        assert not app.exception, name
        expected_code = next(code for code, full_name in ELIGIBLE_NAMES.items() if full_name == name)
        reference = snapshot["by_state"][expected_code]
        overview = reference["overview"]
        assert app.metric[0].value == f"{overview['late']/overview['delivered']:.2%}"
        assert plot_specs(app)[0]["data"][0]["x"] == [overview["median_days"], overview["p90_days"]]
        app.radio[0].set_value("Customer Impact").run()
        reviews = plot_specs(app)
        assert reviews[0]["data"][0]["x"] == pytest.approx([overview["on_time_score"], overview["late_score"]])
        assert reviews[1]["data"][0]["x"] == pytest.approx([overview["on_time_one_star"], overview["late_one_star"]])
        assert reviews[2]["data"][0]["x"] == pytest.approx([overview["on_time_score"], overview["score_1_3"], overview["score_4_7"], overview["score_8_plus"]])
        app.radio[0].set_value("Seasonal Planning").run()
        assert not app.exception, name
        late, volume, days = plot_specs(app)
        ordered = sorted(reference["months"], key=lambda m: (-m["late_share"], m["month"]))[:3]
        assert [s["x0"] for s in late["layout"]["shapes"][1:]] == sorted(m["month"] for m in ordered)
        assert late["data"][0]["y"] == pytest.approx([m["late_share"] for m in reference["months"]])
        normal = sorted(m["late_share"] for m in reference["months"])
        assert late["data"][1]["y"][0] == pytest.approx((normal[9]+normal[10])/2)
        assert volume["data"][0]["y"][:3] == [None, None, None]
        assert volume["data"][0]["y"][3:] == pytest.approx([m["volume_change"] for m in reference["months"]][3:])
        assert days["data"][0]["y"] == pytest.approx([m["promised_days"] for m in reference["months"]])
        assert days["data"][1]["y"] == pytest.approx([m["actual_days"] for m in reference["months"]])


@pytest.mark.parametrize("state, expected_median, expected_p90", [
    ("Alagoas", "7 days", "18.2 days"),
    ("Bahia", "7 days", "21.5 days"),
    ("Mato Grosso do Sul", "6.5 days", "19.2 days"),
])
def test_filtered_fractional_delays_are_not_silently_rounded(state, expected_median, expected_p90):
    app = new_app("Promise Reliability")
    app.selectbox[0].set_value(state).run()
    assert not app.exception
    assert [m.value for m in app.metric][1:] == [expected_median, expected_p90]
