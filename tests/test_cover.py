"""Issue #31: the opening brief and route into the existing analysis."""

from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

from dashboard import db

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS_SCREENS = [
    "Promise Reliability", "Customer Impact", "State Priorities", "Seasonal Planning",
]


def test_cover_opens_without_database_and_reproduces_original_email(monkeypatch):
    def unexpected_database():
        raise AssertionError("The cover must not need a database connection")

    monkeypatch.setattr(db, "get_engine", unexpected_database)
    st.cache_data.clear()
    app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run()
    assert not app.exception
    assert app.sidebar.radio[0].value == "Cover"
    assert app.sidebar.radio[0].options == ["Cover", *ANALYSIS_SCREENS]
    assert [title.value for title in app.title] == ["The Delivery Promise"]
    original = (ROOT / "briefs" / "stakeholder-email.md").read_text(encoding="utf-8")
    assert original.strip() in [element.value for element in app.main.markdown]
    assert "TUCANA MARKETPLACE · MSBA TEAM" in [m.value for m in app.main.markdown]
    assert not app.metric
    assert not app.get("plotly_chart")
    assert not app.selectbox
    assert app.button(key="begin-briefing").label == "Begin the briefing →"


def test_briefing_button_and_return_to_cover_preserve_state(engine, monkeypatch):
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    st.cache_data.clear()
    try:
        app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
        app.button(key="begin-briefing").click().run()
        assert not app.exception
        assert app.sidebar.radio[0].value == "Promise Reliability"
        assert app.sidebar.selectbox[0].value == "All states"
        assert next(m.value for m in app.metric if m.label == "Late share") == "6.77%"
        app.sidebar.selectbox[0].set_value("São Paulo").run()
        app.sidebar.radio[0].set_value("Cover").run()
        assert not app.exception
        assert not app.selectbox
        app.button(key="begin-briefing").click().run()
        assert not app.exception
        assert app.sidebar.selectbox[0].value == "São Paulo"
        assert next(m.value for m in app.metric if m.label == "Late share") == "4.49%"
    finally:
        st.cache_data.clear()


def _deliveries(app) -> int:
    """How many full-screen box deliveries the page is playing."""
    return sum('class="delivery"' in element.proto.body for element in app.get("html"))


def test_box_delivery_plays_on_page_changes_only(engine, monkeypatch):
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    st.cache_data.clear()
    try:
        app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
        assert _deliveries(app) == 0  # opening the app
        app.button(key="begin-briefing").click().run()
        assert _deliveries(app) == 1
        app.sidebar.selectbox[0].set_value("São Paulo").run()
        assert _deliveries(app) == 0  # choosing a state
        for screen in [*ANALYSIS_SCREENS[1:], "Cover"]:
            app.sidebar.radio[0].set_value(screen).run()
            assert not app.exception
            assert _deliveries(app) == 1, screen
    finally:
        st.cache_data.clear()
