# The Delivery Promise

A delivery-performance dashboard for Camila Duarte, Head of Delivery
Operations at Tucana Marketplace. It helps decide where and when to
investigate adding delivery capacity before the holidays, and where
promised delivery dates are not being kept.

**Live app:** https://forest-team-12-dashboard-tucana.streamlit.app

---

## What it answers

The app opens on a cover page with the stakeholder's email, followed by one
screen for each of the four questions in it.

| Screen | Question | Headline finding |
|---|---|---|
| Promise Reliability | How often do we miss the promised date? | 6.77% of delivered orders arrived late (6,534 of 96,470). The median late order was 7 days late; 10% were more than 22 days late. |
| Customer Impact | How much does being late hurt reviews? | Late orders average 2.27 stars against 4.29 on time, and 53.8% get 1 star against 6.6%. |
| State Priorities | Which states are let down most? | Alagoas has the highest late rate (21.4%); São Paulo has the most late orders (1,820). The two top-five lists share no state. |
| Seasonal Planning | When do we break the promise most? | A normal month is 4.44% late. The worst were March 2025 (19.0%), February 2025 (14.1%) and November 2024 (12.4%). |

A **customer state** filter on Promise Reliability, Customer Impact and
Seasonal Planning shows the same figures for any of the 21 states with at
least 300 delivered orders.

## How to read the numbers

- The data is historical: orders from 4 September 2023 to 17 October 2025.
  Monthly figures cover the 20 full months from January 2024 to August 2025.
- **Late** means delivered after the date promised at checkout. Arriving on
  the promised day is on time.
- Each order counts one review, the latest one.
- The dashboard shows where and when deliveries were late. It does not show
  why, what extra capacity would cost, or what will happen this season.

Full definitions are in [`spec.md`](spec.md).

## Team

| Name | Role |
|---|---|
| Elise Johnson | Delivery Lead |
| Anna Trivette | Data Lead |
| Esteban Cifuentes Coyoy | Design Lead |
| Henry Hubbard | Spec Lead |
| Joe Viscione | Pitch Lead |

---

## Run it on your laptop

You need the password for the `tucana` database on the course server.

```bash
conda create -n dashboard python=3.12 -y
conda activate dashboard
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then fill in the connection details
streamlit run streamlit_app.py
```

## Test it

```bash
pytest
```

The tests check the figures on screen against independent database queries.
Tests that need the database are skipped until `.streamlit/secrets.toml`
exists.

The live app runs on Streamlit Community Cloud and redeploys after every
merge to `main`.

## What is where

| Path | What it is |
|---|---|
| `streamlit_app.py` | The cover page and four screens |
| `dashboard/db.py` | The database connection |
| `dashboard/metrics.py` | One function per figure on screen |
| `dashboard/charts.py` | Headlines, number tiles and charts |
| `tests/` | The tests |
| `briefs/stakeholder-email.md` | The stakeholder's request |
| `spec.md` | What the dashboard must show, and metric definitions |
| `design.md` | Screen layouts and style rules |
| `ROADMAP.md` | Project phases |
| `ROLES.md` | Who owns what |
