# Spec: Tucana delivery-promise dashboard

Source brief: `briefs/stakeholder-email.md` (Camila Duarte, Head of Delivery Operations).

## Stakeholder and decision

**Reader:** Camila Duarte, Head of Delivery Operations, Tucana Marketplace.
She opens the dashboard before the peak-season review and shows it to the
leadership team (non-logistics) in a five-minute agenda slot, so every
answer must be obvious at a glance.

**Decision:** Before the holidays, decide where (which states) and when
(which stretches of the year) to add delivery capacity, and where to stop
promising delivery dates Tucana can't keep, starting with whether late
delivery hurts customer reviews enough to justify the spending at all.

**Context:** Last November (November 2024 in the data) orders jumped about
63% over October and the share delivered late roughly tripled. The data runs
from September 2023 to October 2025, so the dashboard plans for this
November from last year's pattern.

## Framed questions

Brief question 1: how often do we miss the delivery date we promise at checkout?

1. Of all delivered orders, what share arrived after the delivery date promised at checkout?
2. When an order is late, how many days late is it: the median, and the worst 10%?

Brief question 2: how much does a late delivery hurt what customers think of us?

3. What is the average review score for orders delivered on time versus orders delivered late?
4. What share of on-time orders get a 1-star review, versus late orders?
5. How does the average review score fall as lateness grows (on time, 1–3 days late, 4–7 days late, more than 7 days late)?

Brief question 3: which states do our customers get let down in most often?

6. Which five customer states have the highest share of delivered orders arriving late, among states with at least 300 delivered orders?
7. Which five customer states have the most late deliveries in total, so a large state with a moderate late rate is not hidden behind a small state with a high one?

Brief question 4: at what times of year do we break our promise most, compared with a normal month?

8. For each full month from January 2024 to August 2025, what share of delivered orders arrived late, and which months were furthest above a normal (median) month?
9. In those worst months, did order volume spike above the previous three months, or did lateness rise without extra orders?
10. In those worst months, did checkout still promise the usual delivery time (days from order to promised date) while actual delivery took longer?

## Metric definitions

Shared terms used below:

- **Delivered order:** `orders.status = 'delivered'` and `orders.delivered_at` is not null (96,470 orders; 8 orders marked delivered with no delivery date are excluded because they cannot be judged).
- **Days late:** `orders.delivered_at::date - orders.estimated_delivery_date`. **Late** means days late > 0; arriving on the promised day is on time.
- **Order's review:** the latest review for the order (latest `reviews.created_on`, ties broken by highest `reviews.review_id`), so each order counts once (547 orders have more than one review).
- **Order month:** the calendar month of `orders.ordered_at` (when the promise was made).
- **Analysis window (monthly metrics):** orders placed 2024-01-01 to 2025-08-31, the 20 full months.
- **Date scope:** Q1–Q7 use all delivered orders regardless of date (late share 6.77%, 96,470 orders); the monthly metrics (Q8–Q10) use the analysis window (late share 6.79%, 96,203 orders). The gap comes from the thin months at either end and is expected.

| Metric | Formula | Granularity | Filters | Source |
|---|---|---|---|---|
| Late share (Q1) | late delivered orders ÷ delivered orders × 100 | One number for the whole period | Delivered orders | `orders.status`, `orders.delivered_at`, `orders.estimated_delivery_date` |
| Median days late (Q2) | median of days late, over late orders | One number | Delivered orders that are late | `orders.delivered_at`, `orders.estimated_delivery_date` |
| 90th-percentile days late (Q2) | 90th percentile of days late, over late orders | One number | Delivered orders that are late | `orders.delivered_at`, `orders.estimated_delivery_date` |
| Average review score, on time vs late (Q3) | mean of the order's review score, per group | One row per group (on time, late) | Delivered orders with a review | `orders.*` as above, `reviews.order_id`, `reviews.score`, `reviews.created_on`, `reviews.review_id` |
| 1-star share, on time vs late (Q4) | orders whose review score = 1 ÷ orders with a review × 100, per group | One row per group (on time, late) | Delivered orders with a review | as Q3 |
| Average review score by lateness band (Q5) | mean of the order's review score, per band | One row per band: on time (≤ 0), 1–3, 4–7, 8+ days late | Delivered orders with a review | as Q3 |
| State late share (Q6) | late delivered orders ÷ delivered orders × 100, per customer state; top 5 | One row per customer state | Delivered orders; states with ≥ 300 delivered orders | `orders.customer_id`, `customers.customer_id`, `customers.state`, plus Q1 columns |
| State late count (Q7) | count of late delivered orders, per customer state; top 5 | One row per customer state | Delivered orders | as Q6 |
| Monthly late share (Q8) | late delivered orders ÷ delivered orders × 100, per order month | One row per order month | Delivered orders in the analysis window | `orders.ordered_at` plus Q1 columns |
| Normal-month late share (Q8) | median of the 20 monthly late shares | One number | Analysis window | derived from Monthly late share |
| Gap to normal month (Q8) | monthly late share − normal-month late share, in percentage points | One row per order month | Analysis window | derived |
| Orders placed per month (Q9) | count of all orders (any status) per order month | One row per order month | Analysis window | `orders.order_id`, `orders.ordered_at` |
| Volume change vs previous 3 months (Q9) | (orders placed in month ÷ average orders placed in the 3 prior months − 1) × 100 | One row per order month | Only months whose 3 prior months all fall in the analysis window (April 2024 onward); January–March 2024 show "not enough history" and no value, because late 2023 holds almost no orders and would produce false spikes (+638% in January 2024) | derived from Orders placed per month |
| Median promised days (Q10) | median of `estimated_delivery_date - ordered_at::date` | One row per order month | Delivered orders in the analysis window | `orders.ordered_at`, `orders.estimated_delivery_date` |
| Median actual days (Q10) | median of `delivered_at::date - ordered_at::date` | One row per order month | Delivered orders in the analysis window | `orders.ordered_at`, `orders.delivered_at` |

Values confirmed against the database on 2026-11-30: late share 6.77% (6,534 of 96,470); median 7 and 90th percentile 22 days late; average score 4.29 on time vs 2.27 late; 1-star share 6.6% vs 53.8%; by band 4.29 / 3.29 / 2.11 / 1.70; normal-month late share 4.44% (4.443%, the middle of the 20 monthly shares); November 2024 12.4% late with orders +71% vs the previous 3 months; March 2025 19.0% late with orders +10%.

## Data sources

| Table | Columns used | One row is |
|---|---|---|
| `orders` | `order_id`, `customer_id`, `status`, `ordered_at`, `delivered_at`, `estimated_delivery_date` | One order placed by one customer |
| `reviews` | `review_id`, `order_id`, `score`, `created_on` | One customer review of an order |
| `customers` | `customer_id`, `state` | The customer on one order |

## Screens and interactions

Four screens, one per question in Camila's email, in the order she asked
them, so she can walk leadership through how often, whether it matters,
where, and when. Each screen carries one takeaway headline.

| Screen | Answers | Framed questions | Shows | Filters |
|---|---|---|---|---|
| 1. How often we're late | Brief Q1 | 1, 2 | Late share as a headline number (6.77%); median and 90th-percentile days late as two number tiles | Customer state |
| 2. Does late hurt reviews? | Brief Q2 | 3, 4, 5 | Average review score on time vs late; 1-star share on time vs late; average score by lateness band (on time, 1–3, 4–7, 8+ days late) | Customer state |
| 3. Where we let customers down | Brief Q3 | 6, 7 | Top five states by late share (states with ≥ 300 delivered orders) and top five states by late count, side by side | None |
| 4. When we break the promise | Brief Q4 | 8, 9, 10 | Monthly late share, January 2024–August 2025, with the normal (median) month as a reference line and the three months furthest above it highlighted; volume change vs the previous 3 months; median promised days vs median actual days per month | Customer state |

One filter: **customer state**, in the sidebar, on screens 1, 2 and 4. Its
default is "All states", which shows the figures in the acceptance criteria,
so Camila can present without touching it. Choosing a state lets her show
leadership one state's late share, review damage and calendar, linking
"where" to "when" for the capacity decision. The list offers only the 21
states with at least 300 delivered orders (the same cut-off as question 6),
shown by full name; smaller states have too few orders a month for a
monthly chart. Every figure on those screens, including the normal-month
line, the three highlighted months and the volume change, is recomputed
for the chosen state. Screen 3 has no filter, because it ranks the states.

**Thin months (screen 4, one state chosen):** a month with fewer than 30
delivered orders in the chosen state is a thin month. It shows in grey,
labelled "too few orders", with no value on any screen 4 chart; it is left
out of the normal-month median and cannot be one of the three highlighted
months. A month's volume change needs that month and its 3 prior months all
at 30 or more. A state with no month at 30 or more shows a short note in
place of the screen 4 charts. "All states" has no thin months (every month
has 800 or more). Why: 114 of the 420 state-months have fewer than 30
delivered orders, and one or two late orders would swing them by 5–10
points (approved by Henry Hubbard, Spec Lead, 2026-12-01).

Notes (approved by Henry Hubbard, Spec Lead; the first two come from Joe Viscione's Q9 review; the last three, and the customer-state filter above, were added by Joe Viscione and approved by Henry Hubbard on 2026-12-01):

- The volume-change chart plots April 2024 onward only; January–March 2024 are marked "not enough history".
- Label January–May 2024 as "launch ramp-up" so May 2024's +62% volume change is not read as a seasonal surge like November 2024's +71%.
- Show full state names, not codes (RJ = Rio de Janeiro).
- Screen 4: the monthly late share chart is the main chart; volume change and promised vs actual days sit beneath it as supporting charts.
- Screen 4: the promised vs actual headline says the promise held while delivery slowed (February–March 2025 took 13–14 days against 10 in October 2024, with 22–25 days promised in each of those months), so the gap between the two lines is not read as "we deliver early".
- Screen 3: the two top-five lists share no state; its headline says so (small states are late most often, large states hold most of the late orders).

## Acceptance criteria

- **AC-1** (question 9): Given the volume change vs the previous 3 months, when it is computed for every month from January 2024 to August 2025, then January, February and March 2024 show "not enough history" and no value, April 2024 shows +37%, and November 2024 shows +71%.
- **AC-2** (question 1, screen 1): Given all delivered orders, when screen 1 loads, then the headline late share shows 6.77% (6,534 late of 96,470 delivered orders).
- **AC-3** (question 2, screen 1): Given the delivered orders that are late, when screen 1 loads, then the median days late tile shows 7 days and the 90th-percentile tile shows 22 days.
- **AC-4** (question 3, screen 2): Given delivered orders with a review (89,443 on time, 6,381 late), when screen 2 loads, then the average review score shows 4.29 for on-time orders and 2.27 for late orders.
- **AC-5** (question 4, screen 2): Given the same orders, when screen 2 loads, then the 1-star share shows 6.6% for on-time orders and 53.8% for late orders.
- **AC-6** (question 5, screen 2): Given the same orders, when screen 2 loads, then the average review score by lateness band shows, in this order, on time 4.29, 1–3 days late 3.29, 4–7 days late 2.11, more than 7 days late 1.70.
- **AC-7** (question 6, screen 3): Given customer states with at least 300 delivered orders, when screen 3 loads, then the top five by late share show, in this order, Alagoas 21.4%, Maranhão 17.4%, Sergipe 15.2%, Piauí 13.9%, Ceará 13.8%, with full state names.
- **AC-8** (question 7, screen 3): Given all customer states, when screen 3 loads, then the top five by late deliveries show, in this order, São Paulo 1,820, Rio de Janeiro 1,495, Minas Gerais 519, Bahia 396, Rio Grande do Sul 325, with full state names.
- **AC-9** (question 8, screen 4): Given the monthly late share chart, when screen 4 loads, then it shows exactly the 20 months from January 2024 to August 2025, a normal-month reference line at 4.44%, and highlights exactly three months: March 2025 (19.0%), February 2025 (14.1%) and November 2024 (12.4%).
- **AC-10** (question 9, screen 4): Given the three highlighted months, when screen 4 loads, then the volume change vs the previous 3 months shows November 2024 +71%, February 2025 −1% and March 2025 +10%, and January–May 2024 carry the "launch ramp-up" label.
- **AC-11** (question 10, screen 4): Given median promised and actual delivery days per order month, when screen 4 loads, then November 2024 shows 23 promised vs 13 actual, February 2025 25 vs 14, March 2025 22 vs 13, and October 2024 (the normal month before the peak) 23 vs 10.
- **AC-12** (all screens): Given the dashboard, when it loads, then it has exactly four screens in the order 1–4 above, each opens with one takeaway headline, and the only filter is customer state, on screens 1, 2 and 4, defaulting to "All states".
  - The cover page added in Make it yours is not one of the four screens; AC-12 counts the four analysis screens.
- **AC-13** (filter, screens 1, 2 and 4): Given the customer state filter, when it is opened, then it lists exactly the 21 states with at least 300 delivered orders, by full name; and when São Paulo is chosen, then screen 1 shows 4.49% late (1,820 of 40,494), median 5 and 90th percentile 17 days late, screen 2 shows an average review of 4.32 on time vs 2.55 late, and screen 4 shows 20 months with the normal-month line at 3.26%.
- **AC-14** (question 8, screen 4, filter): Given the customer state filter, when Ceará is chosen, then January, February and March 2024 (8, 13 and 26 delivered orders) show "too few orders" with no value, the normal-month line is at 4.76% (the median of the 17 other months), and the three highlighted months are March 2025 (50.5%), February 2025 (39.3%) and November 2024 (26.2%); and when Sergipe is chosen (no month with 30 or more delivered orders), then screen 4 shows a short note in place of its charts.
- **AC-15** (question 9, screen 4): Given the volume change vs the previous 3 months for the three highlighted months, when screen 4 loads with All states, then the volume chart's headline says November 2024 (+71%) came with an order surge while February 2025 (−1%) and March 2025 (+10%) ran late without one, where a surge is a volume change of +25% or more; for a chosen state the headline applies the same rule to its own highlighted months.
- **AC-16** (question 10, screen 4): Given median promised and actual delivery days, when screen 4 loads with All states, then the promised vs actual chart's headline says checkout kept promising 22–25 days while delivery slowed to 13–14 days in the highlighted months, from 10 days in October 2024; for a chosen state the headline uses its own months and values.

## Out of scope

- **Filters other than customer state** (date pickers, category selectors) and drill-downs: Camila presents rather than explores. They can be added later in Make it yours.
- **Forecasts:** the dashboard shows last year's pattern; it does not predict this November's volume or late share.
- **Cost of capacity:** Tucana has no shipping cost, carrier or warehouse data, so the dashboard shows where and when, not how much to spend.
- **Why an order was late** (seller hand-off vs carrier transit): question 10 compares promised and actual days only.
- **Seller, product and category breakdowns.**
- **Geography below the state** (city, zip code).
- **Orders that were not delivered** (canceled, unavailable, in transit) and the 8 orders marked delivered with no delivery date.
- **Months outside January 2024–August 2025** on the monthly charts; late 2023 and September–October 2025 hold too few orders.
