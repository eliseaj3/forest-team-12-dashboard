# Review the Tucana mockup

Open this repository in VS Code, then choose **Terminal → New Terminal**.
Use the existing `dashboard` Conda environment with the repository's packages installed.

Run this from the repository folder:

```sh
conda run -n dashboard python -m streamlit run mockup.py
```

Open the Local URL printed in the terminal, usually <http://localhost:8501>.
If another app is using that port, use the URL Streamlit actually prints.

Use **Screens** in the sidebar to move between the cover and the four
analysis screens. **Open Promise Reliability** on the cover opens the first
analysis screen. Hover over chart marks for values; the monthly charts
also have legends that can hide or restore a line. There are no analytical
filters except **Customer state** in the sidebar on Promise Reliability,
Customer Impact and Seasonal Planning. It defaults to **All states** and
offers 21 eligible states by full name. Selecting a state updates all of
that screen's figures, including the seasonal reference and worst months.
The choice persists as you navigate; State Priorities always ranks all states.
Stop the app with **Ctrl+C** in the terminal.

Every screen starts with **Mockup: made-up numbers**. All figures now use
fixed historical reference fixtures matching the finalized specification's
acceptance cases. They support design review, not live reporting.
The mockup never reads database credentials or refreshes from the database.

- Q1–Q7 cover orders placed **4 September 2023–17 October 2025**.
- Q8–Q10 cover **January 2024–August 2025**. January–May 2024 is annotated
  as launch ramp-up; volume comparisons start in April 2024.
- None of these screens reports current November 2026 performance.

For visual review, share screenshots of all five screens, including the
lower sections on long pages. Check whether each answer is understandable
in five seconds and every element helps answer its stated question.
Specifically check the large lateness-band chart, the 7/22-day delay
comparison, the two state rankings and no-overlap message, and the aligned
November/March monthly charts. Esteban Cifuentes Coyoy approved the current
mockup for team review on 30 November 2026. Team review is pending; the pull
request must remain open until review and explicit merge authorization.
Resume Dashkit Design at step 5 (Merge) after team review.
