# Design

How the dashboard looks: each screen as drawn, and the style rules every
chart follows. `/dashkit:design` drew the screens from `spec.md` and built
the prototype, retired in Issue #29; `/dashkit:review-dashboard` checks the
finished app against this file. The rules live in code in `dashboard/charts.py` and
`.streamlit/config.toml`, with page presentation in `dashboard/style.css`;
change a rule here and there together. The artwork is in `dashboard/art.py`.
Issue #31 set the executive-briefing design. A second Make it yours round,
proposed by Henry Hubbard, gives it a Brazil identity and the box delivery; it
merges only with the Design Lead's approval on its pull request.

---

## Screens

### Approved chart choices

Issue #31 retains all chart choices and calculations below. The current
application uses live database queries, not the retired prototype fixtures.
All screen drawings below describe the working application; the original
prototype approval is preserved separately as a historical record.

Revised against finalized `origin/main` specification at commit
`34f858d40f28777c72caa741a324ba8f80c13946` (Henry's merged PR #6).
The Design Lead approved the revisions after Joe confirmed the requirements.
Esteban Cifuentes Coyoy approved the current dashboard mockup for team review
on 30 November 2026. `spec.md` has not been edited.

Navigation: Cover, then four analysis screens in Camila's question order:
Promise Reliability, Customer Impact, State Priorities, Seasonal Planning.
The cover is retained by the Design Lead's explicit instruction; AC-12's four
screens are the four analysis screens, with this approved cover exception.

| Question | Chart or presentation | Why | Headline tiles |
|---|---|---|---|
| Q1: Share delivered late | Prominent late-share KPI plus late count and delivered denominator; no duplicate share chart | Gives the answer immediately | Late share versus on-time share |
| Q2: Median and 90th-percentile delay | Two KPI tiles, compact horizontal comparison bars, plain-language explanations | Distinguishes typical delay from the long-delay threshold | Median versus 90th percentile, and vice versa; no target implied |
| Q3: Average review score on time versus late | Compact horizontal bars on a 0–5 scale | Shows the review-score gap | Late-order score versus on-time score |
| Q4: 1-star share on time versus late | Compact horizontal percentage bars | Shows how often the worst review occurs | Late-order 1-star share versus on-time share |
| Q5: Average review score by lateness band | Large ordered horizontal bars: on time, 1–3, 4–7, 8+ days late | Makes the change visible without reordering bands | 8+ days late score versus on-time score |
| Q6: Five highest state late rates, at least 300 delivered orders | Ranked horizontal percentage bars with delivered counts and overall reference | Shows reliability with a sample-size floor | Highest state late rate versus overall rate |
| Q7: Five highest late counts | Ranked horizontal count bars beside Q6, with explicit overlap information | Shows scale alongside reliability | Highest state late count as share of total; shared-state count out of five |
| Q8: Monthly late share versus normal | PRIMARY monthly line, median reference and exactly three worst-month markers | Shows the main seasonal answer | Three worst-month late shares, each versus selected state's normal month |
| Q9: Monthly volume change versus previous three months | Supporting percentage-change line; values start April 2024 | Compares relative volume pressure directly | Shared seasonal tile row; rounded focus-month growth in headline |
| Q10: Median promised versus actual days | Supporting paired monthly lines, with October context and focus-month values | Shows delivery slowing while promise windows broadly held; does not claim typical orders exceeded their promise | Shared seasonal tile row; exact medians in caption |

### Shared interactions, reporting scope, and source

- Only filter: **Customer state** in the sidebar on Promise Reliability,
  Customer Impact and Seasonal Planning. Default **All states**; 21 eligible
  states with at least 300 delivered orders, plus that default option. Show
  full state names, alphabetically. State Priorities and Cover have no filter.
- Selecting a state updates every figure on the applicable screen: counts,
  percentages, delay measures, review averages and shares, all four review
  bands, monthly series, median normal-month reference, worst three months,
  volume changes, promised/actual medians, headlines and comparisons.
  The selection persists across navigation, including a visit to the
  unfiltered State Priorities screen. Returning to All states restores the
  default acceptance-reference figures.
- Q1–Q7 use all delivered orders regardless of date, except review metrics
  require the latest review per order. The full historical order-date
  extent is 4 September 2023–17 October 2025; this is a scope label, not an
  additional date filter. Delivered requires status delivered and a
  non-null actual delivery date. Arriving on the promise date is on time.
- Q8–Q10 use exactly January 2024–August 2025, 20 complete order months.
  Delivery measures use delivered orders; Q9 explicitly counts all order
  statuses for order volume, the exception to the general exclusion of
  undelivered orders from delivery/review metrics.
- Q9 has no comparison value for January–March 2024: mark **not enough
  history**. Its line begins April 2024, using that month's preceding three
  months. Preserve the common 20-month axis, with no fabricated early
  comparison values. Annotate January–May 2024 as **launch ramp-up** on all
  three monthly charts; do not label the ramp as recurring seasonality.
- Normal means the median of the 20 monthly late shares, recomputed for
  the selected state; it is not a service target. At All states the
  unrounded reference is 4.443433…%, displayed **4.44%**. São Paulo shows
  **3.26%**. The three highlighted months are the selected state's highest
  late shares (unrounded), ties resolved by month ascending, never a fixed
  list left unchanged after filtering.
- All states highlights March 2025 (19.0%), February 2025 (14.1%) and
  November 2024 (12.4%). They receive three shared date markers on the
  monthly charts. October 2024 is explanatory delivery-time context, not a
  fourth highlighted month on Q8.
- Historical prototype (retired in Issue #29): the mockup read fixed local
  reference fixtures from `mockup_reference.json`; it never imported the database layer, read
  credentials, or made live database requests. The snapshot preserved the
  previous aggregate data and added independently queried state summaries
  and 20 monthly rows for each of the 21 eligible states plus All states.
  It recorded the read-only SQL and verification time; no credentials.
- In the retired prototype, every screen started with exactly
  `st.warning("Mockup: made-up numbers")`.
  Source captions identified fixed historical reference fixtures for design
  review; they were not live calculations or current November 2026
  performance. Earlier illustrative values were replaced with the
  finalized specification's historical reference cases; do not describe
  any future illustrative additions as verified findings.
- Review differences are associations, not proven effects of spending.
  State rankings suggest investigation priorities, not causes or a proven
  capacity solution. No forecasts, costs, seller/category/product views,
  sub-state geography, extra filters, or drill-downs are introduced.

### Cover — Brazil identity

```text
SIDEBAR (FOREST GREEN)          MAIN — FOREST-GREEN HERO; ART ON THE RIGHT
Tucana Marketplace              TUCANA MARKETPLACE · MSBA TEAM
The Delivery Promise            The Delivery Promise
                                An executive briefing on delivery reliability,
Cover [default]                  customer experience, and investigation priorities.
Promise Reliability             [Begin the briefing →]   (yellow button)
Customer Impact                 ART: toucan carrying a Tucana box past the sun,
                                Rio-style hills, bay, promenade waves
State Priorities                WHITE READING PANEL ON WARM-WHITE PAGE
Seasonal Planning               Stakeholder brief
                                [Complete original email, headers and signature]
```

No takeaway, KPI row or customer-state filter on the cover. The button
opens the first analysis screen, Promise Reliability. The email is read directly
from `briefs/stakeholder-email.md` and rendered without rewriting, abbreviation,
or an expander. The cover does not query the database. Returning to the cover
retains the chosen state; beginning again restores it on Promise Reliability.
On a narrow screen the art sits under the button.

### Box delivery and route — every page

- **Box delivery:** each page change plays a full-screen transition. The toucan
  flies in, drops a box and leaves; the box opens and its light becomes the
  next page. From the cover it takes 2.8 seconds; between pages, and back to
  the cover, 1.7 seconds. It plays while the numbers load. Opening the app or
  choosing a state does not play it.
- **Delivery route:** each analysis screen opens with a line of four stops, *How
  often? → Why it matters → Where? → When?* A small box slides to the current
  stop once the full-screen delivery clears. It shows place in the story, never
  a measure.
- A viewer whose device asks for reduced motion sees neither animation.

### 1. Promise Reliability

```text
DELIVERY ROUTE; WARM-WHITE PAGE; BLACK TEXT; ORANGE CHART EMPHASIS; WHITE CARDS
TITLE: Promise Reliability
BRIEFING QUESTION: How often do we break our promises?
SIDEBAR: Navigation | Customer state: All states [21 full-name options]
         Q1–Q7 scope: full historical period; not November 2026 performance
TAKEAWAY: 6.77% of delivered orders missed the promised date.
CAPTION: Historical database results; selected state; delivered orders.

THREE TILES
Late share: 6.77%       Median: 7 days          90th percentile: 22 days
vs 93.2% on time       vs 22-day 90th pctl     vs 7-day median

Q1: 6,534 of 96,470 delivered orders are late.
    Supporting denominator; no redundant on-time-versus-late chart.
    Missing delivery dates are excluded.
Q2: Median delay is 7 days; the 90th-percentile delay is 22 days.
    COMPACT HORIZONTAL COMPARISON BARS, with direct day labels.
    Median: middle of the late-order delay distribution.
    90th percentile: about 90% are no more than 22 days late;
    about 10% are later. This is not an approved service target.
```

For São Paulo the tiles become 4.49%, 5 days, 17 days and Q1 shows
1,820 of 40,494. Every supporting value and explanation follows the filter.

### 2. Customer Impact

```text
DELIVERY ROUTE; WARM-WHITE PAGE; BLACK TEXT; ORANGE CHART EMPHASIS; WHITE CARDS
TITLE: Customer Impact
BRIEFING QUESTION: Why does it matter?
SIDEBAR: Navigation | Customer state: All states [21 full-name options]
         Full historical period; latest review per delivered order
TAKEAWAY: Late orders average 2.27 stars versus 4.29 on time.
CAPTION: 89,443 on-time and 6,381 late reviewed orders; selected state.

THREE TILES
Late review score: 2.27   Late 1-star share: 53.8%   8+ days score: 1.70
vs 4.29 on time          vs 6.6% on time             vs 4.29 on time

Q3: Being late costs 2.02 stars per review on average.
    On time 4.29 / Late 2.27 — compact horizontal bars, 0–5 stars.
Q4: On time 6.6% / Late 53.8% — compact percentage bars.
Q5: Review scores fall from 4.29 to 1.70 as lateness grows.
    LARGE FULL-WIDTH ORDERED HORIZONTAL BAR CHART, 0–5 stars.
    On time        ===================== 4.29
    1–3 days late  ================      3.29
    4–7 days late  ==========            2.11
    8+ days late   ========              1.70
```

Q5 keeps twice the chart height of Q3/Q4. Scores and shares are recomputed
for the chosen state; São Paulo shows 4.32 on time versus 2.55 late.

### 3. State Priorities

```text
DELIVERY ROUTE; WARM-WHITE PAGE; BLACK TEXT; ORANGE CHART EMPHASIS; WHITE CARDS
TITLE: State Priorities
BRIEFING QUESTION: Where are the problems concentrated?
SIDEBAR: Navigation | All states ranked; NO customer-state filter
TAKEAWAY: The two top-five rankings share no state: smaller states lead
          on late rate; larger states hold most late orders.
CAPTION: Full historical period; delivered orders; customer state.

THREE TILES
Alagoas late rate: 21.4%   São Paulo late count: 1,820   Shared states: 0
vs 6.8% overall           of 6,534 total late           of 5 possible

Q6: TOP-FIVE PERCENTAGE BARS     Q7: TOP-FIVE COUNT BARS
Alagoas      21.4%              São Paulo           1,820
Maranhão     17.4%              Rio de Janeiro      1,495
Sergipe      15.2%              Minas Gerais          519
Piauí        13.9%              Bahia                 396
Ceará        13.8%              Rio Grande do Sul     325
Delivered counts shown         Share of all late deliveries shown
At least 300 delivered          All states eligible
Overall-rate reference          Independent count scale

Shared states: None. Do not infer a capacity solution from rankings alone.
```

Full state names appear in headlines, tiles and chart labels. For any
future snapshot with overlap, matching labels explicitly say “In both top
fives”; a state keeps the same color across the two charts.

### 4. Seasonal Planning

```text
DELIVERY ROUTE; WARM-WHITE PAGE; BLACK TEXT; ORANGE CHART EMPHASIS; WHITE CARDS
TITLE: Seasonal Planning
BRIEFING QUESTION: When do the problems intensify?
SIDEBAR: Navigation | Customer state: All states [21 full-name options]
         Jan 2024–Aug 2025; 20 full order months; historical evidence
TAKEAWAY: March 2025 peaked at 19.0% late, versus 4.44% normal.

THREE TILES — SELECTED STATE'S THREE WORST MONTHS
March 2025: 19.0%      February 2025: 14.1%      November 2024: 12.4%
vs 4.44% normal       vs 4.44% normal           vs 4.44% normal

LAUNCH NOTE: January–May 2024: launch ramp-up.
            January–March: not enough history for volume comparison.
Q8: PRIMARY, LARGE MONTHLY LATE-RATE LINE
    Twenty months; normal-month reference at 4.44%.
    Exactly three highlights: March 2025, February 2025, November 2024.
Q9: SUPPORTING MONTHLY VOLUME-CHANGE PERCENTAGE LINE
    April onward only; early months have no comparison values.
    April +37%; November +71%; February −1%; March +10%.
    Each month versus its own preceding-three-month average.
Q10: SUPPORTING PROMISED / ACTUAL MEDIAN-DAY LINES
     Delivery slowed to 13–14 days from 10 in October, while
     promised windows remained broadly 22–25 days.
     October: 23 promised / 10 actual. November: 23 / 13.
     February: 25 / 14. March: 22 / 13.
     Do not imply the typical order exceeded its promised date.

ALL THREE PLOTS
Jan 2024 ------------------------------------------ Aug 2025
[Jan–May launch shading] |Nov 2024| |Feb 2025| |Mar 2025|
Same date limits and plot widths; independent percentage/day scales.
Selected-state figures, normal, worst months and comparisons all update.
```

The two supporting charts sit below Q8. October provides a reference for
slowing, rather than interpreting a gap between separate medians as days
late. For other states the headline describes their actual comparison
without forcing the All states finding onto them.

The production AC-14 thin-month rule is retained: a selected state's months
with fewer than 30 delivered orders show labelled gray shading and no value
across the seasonal charts. They cannot enter the normal-month reference or
the three highlights. Volume comparisons also require three valid preceding
months; a state with no eligible months shows an explanatory note.

### Acceptance checks and approval checkpoint

Historical record: the prototype files and their tests were retired in Issue #29.
The design approval and checkpoint recorded below describe the original design
review, not a pending checkpoint for the production dashboard.

`tests/test_mockup.py` covered AC-1 through AC-13: order and approved cover;
three tiles and correct questions per analysis screen; default reliability
and review values; full-name state rankings and no overlap; 20 months,
three dynamic highlights, 4.44% reference, April baseline start, volume
benchmarks, launch annotation, and promised/actual values; exactly 21
eligible states plus All states; São Paulo's specified values; all eligible
states' recalculated figures and selection persistence. It also guarded
against database access and extra analysis controls. These checks validated
the offline prototype, not a production query implementation.

Context-percentage reporting remains unavailable and explicitly waived.
The Design Lead approved the current mockup, including the cover and all four
analysis screens, for team review on 30 November 2026. This approval authorizes
the design commit, push and pull request targeting `main`. Team review is
pending; do not merge the pull request yet. Resume Dashkit Design at step 5
(Merge) after the team has reviewed and merge is authorized. `spec.md` remains
unchanged.

---

## Make it yours

We want Camila to feel confident, prepared, and equipped to make an
evidence-based case to leadership. “Tucana Marketplace — The Delivery Promise”
is an executive briefing, and its four-screen story moves from how often
promises are broken, through customer experience, to the states and periods
deserving further investigation.

Its identity is Brazilian, because Tucana's customers are. Tucana is also the
toucan constellation, so a toucan delivers the briefing: it carries a box on
the cover and drops one to open every page. A small box then moves along the
route at the top of each screen, so leadership can see where they are in
Camila's five minutes. The art stays on the cover, the transition and the
route; the charts stay plain.

We preserve the original stakeholder email and all existing calculations and
controls. We do not present rankings or review associations as proven causes or
solutions. The first round (Issue #31, led by Esteban Cifuentes Coyoy) set the
briefing format, cover and number cards in black and gold; this round, proposed
by Henry Hubbard, keeps that format and replaces the black and gold.

---

## Style rules

These are the shared style rules, applied consistently through the
chart helpers, Streamlit theme, and named containers in `dashboard/style.css`.

### Page

- Each analysis screen has its title and a short briefing question, followed
  by one sentence stating the main takeaway, then a row
  of three or four headline numbers (`charts.kpi_row`), each shown against a
  comparison: last year, a target, or the average.
- Then one section per framed question, in the order the stakeholder's
  decision needs them.
- Filters sit in the sidebar and apply to the whole screen. Customer state
  defaults to All states; historical periods remain those defined in `spec.md`.
- Number cards use white backgrounds, subtle borders, green top rules, black
  values, and comparison captions within each card. Headings, cards, and
  sections share consistent spacing and one sans-serif type family.
- Navigation carries Tucana Marketplace and The Delivery Promise. The active
  page has a yellow indicator and bold text; keyboard focus remains visible.
- The cover page, where the app opens, is the exception to the rules above:
  it shows the database's name and the stakeholder brief, word for word, and
  needs no takeaway, headline numbers, or filters. How it looks is the
  team's, from Make it yours.

### Choosing a chart

| The question compares | Chart | Helper |
|---|---|---|
| Items ranked by size | Horizontal bars, largest at the top | `charts.ranked_bar` |
| Change over time | A line | `charts.trend_line` |
| Shares of a whole (up to five parts) | Horizontal bars of percentages, not a pie | `charts.ranked_bar(kind="percent")` |
| Exact values someone will look up | A table | `st.dataframe` |
| Ordered groups, such as increasing lateness | Horizontal bars in the meaningful group order, with a common scale | `charts.ordered_bar` |
| Monthly measures compared on the same timeline | Lines with common date positions and explicit reference labels | `charts.monthly_lines` |

Anything else (a distribution, two measures against each other): agree on
the chart with the team before building it, and add a row here.

### Words

- Q1–Q10 references in this document, the specification, and tests are internal
  traceability labels. The application omits them from all visible headings
  and captions so the briefing reads as a business analytics product.
- Every section's headline states its takeaway with the number, computed
  from the data: "The South earns 35% of sales", not "Sales by region"
  (`charts.headline`).
- Under the headline, one caption: the metric, its period, and its filters,
  as `spec.md` defines them.
- Labels in plain words, never column names: "Revenue", not
  `total_revenue`. Sentence case.

### Numbers

- Money in whole dollars ($1,234), with cents under $10 ($5.65); counts
  with separators (1,234); percentages to one decimal (12.3%).
- Bars start at zero.
- Review scores use two decimals (4.30 stars); delay measures explicitly
  label days. Tile comparison captions identify descriptive references
  without implying an approved service target.
- Fractional delay percentiles retain one decimal when needed (18.2 days),
  rather than rounding a filtered state's calculated value to a whole day.
- Finalized specification exceptions: headline late share and the normal-
  month reference use two percentage decimals (6.77%, 4.44%, 3.26%). Q9
  growth headlines use whole percentages (+71%, −1%, +10%); hover values
  retain one decimal. Keep unrounded values for calculations. These narrow
  exceptions serve the stakeholder's explicit acceptance benchmarks.

### Color

- Toucan-beak orange `#C2510C` is the chart accent. It marks what the headline
  is about, mostly late orders. Green stays off the charts because it reads as
  good performance.
- Black `#111111` carries headings, small labels, values, and reference lines.
  Warm white `#F7F5F0` is the page and chart background; white is used for
  number cards and the email panel.
- Forest green `#07392C` is the sidebar and cover background, with warm-white
  text. Leaf green `#0A6148` is the selected page, card top rules and the
  travelled route. Sun yellow `#FFCB2E` is the cover button (black text) and the
  sidebar's indicators, never text on a light background.
- Neutral gray `#767676` supports comparison marks and remains visible against
  the light chart background. Red `#B23B3B` remains reserved for loss or miss.
- January–May launch shading uses neutral gray at 13% opacity, over which the
  accent line keeps at least 3:1 contrast. The 45% thin-month shading is
  unchanged. Focus indicators remain visible.
- A category keeps the same color on every chart.
- Color never carries a meaning alone: the headline or a label says it too.
- Nothing decorative on a chart: no 3-D, no background images, gridlines only where
  reading a value needs them.

### When there is nothing to show

- A filter that leaves no rows shows a short note (`charts.nothing_to_show`)
  in place of an error or an empty chart.
