# Roadmap

Phases in critical-path order: each one needs the one before it. Every task
is a GitHub Issue small enough to finish in one fresh session, with its
acceptance criteria and the tests that prove it.

| Phase | Goal | Issues |
|---|---|---|
| 1. Data connection | The app reads the team's database, locally and on Community Cloud | |
| 2. Data layer | Every metric in the spec has a tested function in `dashboard/metrics.py` | |
| 3. Views | Each stakeholder question has a screen section that answers it, built as `design.md` draws it | |
| 4. Filters | The interactions the spec lists work, and the numbers still reconcile | |
| 5. Polish and deploy | The app follows every rule in `design.md`; `mockup.py` is gone; the live app link is in the README | |
| 6. Make it yours | The team makes the dashboard its own, starting from a cover page; every test still passes. | |

## Critical path

<Which Issues block which; filled in from the spec.>

---

## Dashboard review

When the dashboard is finished, a Pitch Lead (or the Pitch Lead side-quest holder) runs the final review. Each fix
becomes a GitHub Issue labeled `phase-1` through `phase-6`, for the phase it
belongs to, and each review adds one line below.

<Filled in by /dashkit:review-dashboard: one line per review, "- YYYY-MM-DD: fixes in #n, #n".>

---

## Task draft

Approved on 2026-11-30. The cover page is built in Phase 6.

Tests: each name below gets a `_reconciles` test (the figure equals an
independent SQL answer) and a `_shows` test (the spec's value or behavior).
AC-12 layout checks have no figure and get the `_shows` test only. The full
suite stays green after every task.

| # | Phase | Task | AC IDs | Tests (name start) | Depends on | Assignee |
|---|---|---|---|---|---|---|
| T1 (#10) | 1 | Connect the app to `tucana` locally | task criteria | Tests: none new | none | Anna-Angel |
| T2 (#11) | 1 | Confirm the online starter app works | task criteria | Tests: none new | T1 | Anna-Angel |
| T3 (#12) | 2 | Late share | AC-2 | `test_ac2_late_share` | T2 | Anna-Angel |
| T4 (#13) | 2 | Median and 90th-percentile days late | AC-3 | `test_ac3_days_late` | T3 | HenryHubbard |
| T5 (#14) | 2 | Review score and 1-star share | AC-4, AC-5 | `test_ac4_review_score`, `test_ac5_one_star` | T3 | Anna-Angel |
| T6 (#15) | 2 | Review score by lateness band | AC-6 | `test_ac6_score_by_band` | T5 | HenryHubbard |
| T7 (#16) | 2 | State rankings | AC-7, AC-8 | `test_ac7_state_late_share`, `test_ac8_state_late_count` | T3 | Anna-Angel |
| T8 (#17) | 2 | Monthly late share and normal month | AC-9 | `test_ac9_monthly_late` | T3 | HenryHubbard |
| T9 (#18) | 2 | Monthly order volume change | AC-1, AC-10 | `test_ac1_volume_history`, `test_ac10_volume_change` | T3 | JosephViscione |
| T10 (#19) | 2 | Promised vs actual delivery days | AC-11 | `test_ac11_delivery_days` | T3 | HenryHubbard |
| T11 (#20) | 3 | Four-screen navigation and screen 1 | AC-2, AC-3, AC-12 | `test_ac2_screen1`, `test_ac3_screen1`, `test_ac12_screen_order` | T4 | estebancifuentes |
| T12 (#21) | 3 | Screen 2, reviews | AC-4, AC-5, AC-6, AC-12 | `test_ac4_screen2`, `test_ac5_screen2`, `test_ac6_screen2`, `test_ac12_screen2_headline` | T6, T11 | JosephViscione |
| T13 (#22) | 3 | Screen 3, states | AC-7, AC-8, AC-12 | `test_ac7_screen3`, `test_ac8_screen3`, `test_ac12_screen3_headline` | T7, T11 | estebancifuentes |
| T14 (#23) | 3 | Screen 4, main monthly chart | AC-9, AC-12 | `test_ac9_screen4`, `test_ac12_screen4_headline` | T8, T11 | JosephViscione |
| T15 (#24) | 3 | Screen 4, supporting charts | AC-1, AC-10, AC-11 | `test_ac1_screen4`, `test_ac10_screen4`, `test_ac11_screen4` | T9, T10, T14 | estebancifuentes |
| T16 (#25) | 4 | State list and filter on screen 1 | AC-12, AC-13 | `test_ac13_state_list`, `test_ac13_screen1` | T11 | eliseaj3 |
| T17 (#26) | 4 | Filter on screen 2 | AC-13 | `test_ac13_screen2` | T12, T16 | eliseaj3 |
| T18 (#27) | 4 | Filter on screen 4, choice kept between screens | AC-12, AC-13 | `test_ac13_screen4`, `test_ac12_only_filter` | T15, T16 | JosephViscione |
| T19 (#28) | 5 | Style check on all screens | task criteria | Tests: none new | T13, T17, T18 | eliseaj3 |
| T20 (#29) | 5 | Remove the mockup | task criteria | Tests: none new | T19 | estebancifuentes |
| T21 (#30) | 5 | Final deploy and live link | task criteria | Tests: none new | T20 | eliseaj3 |
| T22 (#31) | 6 | Make it yours | task criteria | any new number gets a reconciliation test | T19, T20, T21 | estebancifuentes |

Task criteria:

- **T1:** the connection tests pass, and the local app says it is connected to Tucana.
- **T2:** the README's live link opens the app and shows the same connection.
- **T19:** every screen follows the style rules in `design.md`, and an empty result shows a short note instead of an error.
- **T20:** `mockup.py`, `mockup_reference.json` and `tests/test_mockup.py` are gone.
- **T21:** the README's live link opens the finished four-screen dashboard.
- **T22:** `## Make it yours` in `design.md` on `main` says what the team made its own; the app opens on a cover page with the database's name and the stakeholder brief, word for word; the full suite passes. Run `/dashkit:make-it-yours` once Phase 5 is done; the whole team is welcome.
