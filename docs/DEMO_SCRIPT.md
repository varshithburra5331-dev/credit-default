# 7-Minute Viva Demo Script

## Part 1: Credit Analyst's Day (5 Minutes)
1. **Open the Workbench (`http://127.0.0.1:8000/`):**
   - Point out the shared navbar, `"View as: Credit Analyst"` switcher, reviewer-name box, and Dark/Light mode toggle.
   - Show the live KPI row: `60` customers (`20 LOW`, `20 MEDIUM`, `20 HIGH`), open review flags, rising-risk count, and expected cost.
2. **Search Customer `1001` (LOW Risk):**
   - Type `1001` in the search box (or click the `LOW #1001` quick-pick chip).
   - Walk through the animated risk gauge, `ELIGIBLE` badge + suggested 20% limit increase, strengths (`S01`–`S04`), 5 behaviour metrics, and 6-month Bill-vs-Payment SVG chart.
3. **Open Full Details (`customer.html?id=1001`):**
   - Click **View more details**.
   - Show the plain profile card (noting demographics are profile-only, never risk reasons), last-4 card visual, statements table, payment timeline, and risk history line chart.
4. **Record a Late Statement & See Live Updates:**
   - In **Record Statement & Payment**, enter a high bill (e.g. `45000`) and `0` paid for the current month.
   - Show the derived `pay_status` (`1 month late`), the automatic re-assessment (`Risk X% → Y%`), and the newly triggered review flag (`F03` or `F07`) + Path-to-Eligibility advisor + Cost View.
5. **Review Flags & Watchlist (`flags.html` & `watchlist.html`):**
   - Open **Review Flags**, filter by `Open` / `High`, enter a note, and click **Review** (stamped with your reviewer name).
   - Open **Watchlist** to show the `0–100` momentum ranking (`Rising`, `Stable`, `Improving`).
6. **Cost Lab (`cost.html`):**
   - Show the default `5:1` ratio (`best_threshold = 0.15`, saving ~49.5% vs approving everyone), then slide FN to `20` to watch the optimal threshold drop to `0.04` in real time.

## Part 2: Customer View (1 Minute)
- Switch **"View as"** in the top navbar to **Customer** (opens `journey.html`).
- Open customer `1001` (or click **Preview as customer** on `customer.html`).
- Highlight the warm tone: Credit Health Level (`Prime`), on-time streak, usage meter vs 30% goal, 6 SVG badges, plain-language `"Your Next Step"`, and **zero raw risk percentages**.

## Part 3: Admin View (1 Minute)
- Switch **"View as"** to **Admin** (opens `settings.html`).
- Explain that all business rules (`eligibility_policy`, `risk_bands`, `cost_model`, `flag_rules`, `watchlist_weights`, `advisor_config`, `minimum_due_percent`) live in MySQL `settings`, can be edited with validation, and reset to defaults with one click.
