# Roadmap

Phases in critical-path order: each one needs the one before it. Every task
is a GitHub Issue small enough to finish in one fresh session, with its
acceptance criteria and the tests that prove it.

| Phase | Goal | Issues |
|---|---|---|
| 1. Data connection | The app reads the team's database, locally and on Community Cloud | #10, #11 |
| 2. Data layer | Every metric in the spec has a tested function in `dashboard/metrics.py` | #12, #13, #14, #15, #16, #17, #18, #19 |
| 3. Views | Each stakeholder question has a screen section that answers it, built as `design.md` draws it | #20, #21, #22, #23, #24 |
| 4. Filters | The interactions the spec lists work, and the numbers still reconcile | #25, #26, #27 |
| 5. Polish and deploy | The app follows every rule in `design.md`; `mockup.py` is gone; the live app link is in the README | #28, #29, #30 |
| 6. Make it yours | The team makes the dashboard its own, starting from a cover page; every test still passes. | #31 |

## Critical path

Longest chain, where any delay moves the finish:
#10 → #11 → #12 → #13 → #20 → #23 → #24 → #27 → #28 → #29 → #30 → #31

| Issue | Waits for |
|---|---|
| #10 | nothing |
| #11 | #10 |
| #12 | #11 |
| #13, #14, #16, #17, #18, #19 | #12 |
| #15 | #14 |
| #20 | #13 |
| #21 | #15, #20 |
| #22 | #16, #20 |
| #23 | #17, #20 |
| #24 | #18, #19, #23 |
| #25 | #20 |
| #26 | #21, #25 |
| #27 | #24, #25 |
| #28 | #22, #26, #27 |
| #29 | #28 |
| #30 | #29 |
| #31 | #28, #29, #30 |

---

## Dashboard review

When the dashboard is finished, a Pitch Lead (or the Pitch Lead side-quest holder) runs the final review. Each fix
becomes a GitHub Issue labeled `phase-1` through `phase-6`, for the phase it
belongs to, and each review adds one line below.

<Filled in by /dashkit:review-dashboard: one line per review, "- YYYY-MM-DD: fixes in #n, #n".>
